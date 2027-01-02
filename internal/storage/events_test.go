package storage

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

const testID = "1234567890abcdef1234567890abcdef"

func newScheduleTest(t *testing.T) (string, *Schedule) {
	t.Helper()
	tmp := t.TempDir()
	src := filepath.Join(tmp, "old")
	dst := filepath.Join(tmp, "new")
	j, err := Open(src, func(Record) error { return nil })
	if err != nil {
		t.Fatal(err)
	}
	if err = j.Commit(context.Background(), "k", testID, []byte(`{ "n":1.0 }`)); err != nil {
		t.Fatal(err)
	}
	if err = Migrate(src, dst); err != nil {
		t.Fatal(err)
	}
	s, err := OpenSchedule(dst)
	if err != nil {
		t.Fatal(err)
	}
	return dst, s
}

func TestScheduleMigration(t *testing.T) {
	tmp := t.TempDir()
	old := filepath.Join(tmp, "old")
	dst := filepath.Join(tmp, "new")
	j, err := Open(old, func(Record) error { return nil })
	if err != nil {
		t.Fatal(err)
	}
	payload := []byte(`{ "n":1.0 }`)
	if err = j.Commit(context.Background(), "k", testID, payload); err != nil {
		t.Fatal(err)
	}
	original, err := os.ReadFile(filepath.Join(old, filename("k")))
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(old, ".stage-partial"), []byte("bad"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = Migrate(old, dst); err != nil {
		t.Fatal(err)
	}
	s, err := OpenSchedule(dst)
	if err != nil {
		t.Fatal(err)
	}
	got, err := os.ReadFile(filepath.Join(s.TasksDir(), filename("k")))
	if err != nil || !bytes.Equal(got, original) {
		t.Fatalf("record not preserved: %v", err)
	}
	records, err := readCreationRecords(s.TasksDir())
	if err != nil || len(records) != 1 || records["k"].ID != testID || !bytes.Equal(records["k"].Payload, payload) {
		t.Fatalf("invalid migrated records: %v %v", records, err)
	}
	if _, err = os.Stat(filepath.Join(s.TasksDir(), ".stage-partial")); !os.IsNotExist(err) {
		t.Fatal("staged record copied")
	}
	after, err := os.ReadFile(filepath.Join(old, filename("k")))
	if err != nil || !bytes.Equal(after, original) {
		t.Fatal("source modified")
	}
	if err = Migrate(old, dst); err == nil {
		t.Fatal("overwrote existing destination")
	}
	nested := filepath.Join(old, "nested-migration")
	if err = Migrate(old, nested); err == nil {
		t.Fatal("nested migration changed source")
	}
	if _, err = os.Stat(nested); !os.IsNotExist(err) {
		t.Fatal("nested migration created directory")
	}
	// A partially prepared root has no ready marker; open must fail without
	// creating directories or publishing a marker.
	incomplete := filepath.Join(tmp, "partial")
	if err = os.Mkdir(incomplete, 0700); err != nil {
		t.Fatal(err)
	}
	if err = os.Mkdir(filepath.Join(incomplete, "tasks"), 0700); err != nil {
		t.Fatal(err)
	}
	if _, err = OpenSchedule(incomplete); err == nil {
		t.Fatal("opened incomplete migration")
	}
	if _, err = os.Stat(filepath.Join(incomplete, "ready")); !os.IsNotExist(err) {
		t.Fatal("open created ready marker")
	}
	// A fresh root is equivalent to migrating an empty source.
	fresh := filepath.Join(tmp, "fresh")
	if err = Migrate("", fresh); err != nil {
		t.Fatal(err)
	}
	if s, err = OpenSchedule(fresh); err != nil || s.Epoch != 0 {
		t.Fatalf("fresh root: %v %v", s, err)
	}
}

func TestScheduleEventChain(t *testing.T) {
	dir, s := newScheduleTest(t)
	if s.Epoch != 0 {
		t.Fatal(s.Epoch)
	}
	for i := uint64(1); i <= 3; i++ {
		if epoch, err := s.AdvanceEpoch(); err != nil || epoch != i {
			t.Fatalf("epoch %d: %v", epoch, err)
		}
		s1, err := OpenSchedule(dir)
		if err != nil || s1.Epoch != i {
			t.Fatalf("reload %v: %v", s1, err)
		}
		s = s1
	}
	raw := json.RawMessage(`{"kind":"grant","amount":1.0 }`)
	if err := s.Append(testID, raw); err != nil {
		t.Fatal(err)
	}
	raw2 := json.RawMessage(`{"kind":"done"}`)
	if err := s.Append(testID, raw2); err != nil {
		t.Fatal(err)
	}
	evDir := filepath.Join(dir, "events", testID)
	if err := os.WriteFile(filepath.Join(evDir, ".stage-tail"), []byte("incomplete"), 0600); err != nil {
		t.Fatal(err)
	}
	again, err := OpenSchedule(dir)
	if err != nil {
		t.Fatal(err)
	}
	events, err := again.Events(testID)
	if err != nil || len(events) != 2 || !bytes.Equal(events[0], raw) || !bytes.Equal(events[1], raw2) {
		t.Fatalf("events %s: %v", events, err)
	}
	ids, err := again.EventTaskIDs()
	if err != nil || len(ids) != 1 || ids[0] != testID {
		t.Fatalf("ids %v: %v", ids, err)
	}
}

func TestScheduleCorruption(t *testing.T) {
	for _, mode := range []string{"missing", "checksum", "orphan", "previous", "epoch"} {
		t.Run(mode, func(t *testing.T) {
			dir, s := newScheduleTest(t)
			if _, err := s.AdvanceEpoch(); err != nil {
				t.Fatal(err)
			}
			for i := 0; i < 3; i++ {
				if err := s.Append(testID, json.RawMessage(`{"kind":"state"}`)); err != nil {
					t.Fatal(err)
				}
			}
			evDir := filepath.Join(dir, "events", testID)
			path := filepath.Join(evDir, seqName(2))
			switch mode {
			case "missing":
				if err := os.Remove(path); err != nil {
					t.Fatal(err)
				}
			case "checksum":
				raw, err := os.ReadFile(path)
				if err != nil {
					t.Fatal(err)
				}
				raw[len(raw)-1] ^= 1
				if err = os.WriteFile(path, raw, 0600); err != nil {
					t.Fatal(err)
				}
			case "orphan":
				if err := os.Mkdir(filepath.Join(dir, "events", "abcdef1234567890abcdef1234567890"), 0700); err != nil {
					t.Fatal(err)
				}
			case "previous":
				body, _, err := readChecked(path)
				if err != nil {
					t.Fatal(err)
				}
				var ev envelope
				if err = json.Unmarshal(body, &ev); err != nil {
					t.Fatal(err)
				}
				ev.Prev = "bad"
				body, err = json.Marshal(ev)
				if err != nil {
					t.Fatal(err)
				}
				if err = os.WriteFile(path, checkedBytes(body), 0600); err != nil {
					t.Fatal(err)
				}
			case "epoch":
				path := filepath.Join(dir, "epochs", seqName(1))
				body, _, err := readChecked(path)
				if err != nil {
					t.Fatal(err)
				}
				var ev envelope
				if err = json.Unmarshal(body, &ev); err != nil {
					t.Fatal(err)
				}
				ev.Payload = []byte("2")
				body, err = json.Marshal(ev)
				if err != nil {
					t.Fatal(err)
				}
				if err = os.WriteFile(path, checkedBytes(body), 0600); err != nil {
					t.Fatal(err)
				}
			}
			if _, err := OpenSchedule(dir); err == nil {
				t.Fatal("accepted corrupt journal")
			} else {
				t.Log(err)
			}
		})
	}
}

// Child exits after Sync+Close but before publication, or immediately after
// publication. No cleanup code runs on either path.
func TestSchedulePublicationCrash(t *testing.T) {
	if mode := os.Getenv("P03_SCHEDULE_CHILD_MODE"); mode != "" {
		dir := os.Getenv("P03_SCHEDULE_CHILD_DIR")
		s, err := OpenSchedule(dir)
		if err != nil {
			t.Fatal(err)
		}
		kind := os.Getenv("P03_SCHEDULE_CHILD_KIND")
		raw := json.RawMessage(fmt.Sprintf("{\"kind\":%q}", kind))
		if mode == "before" {
			evDir := filepath.Join(dir, "events", testID)
			if err = os.MkdirAll(evDir, 0700); err != nil {
				t.Fatal(err)
			}
			f, err := os.CreateTemp(evDir, ".stage-")
			if err != nil {
				t.Fatal(err)
			}
			head := s.heads[testID]
			body, err := json.Marshal(envelope{scheduleVersion, head.seq + 1, head.digest, []byte(raw)})
			if err != nil {
				t.Fatal(err)
			}
			if _, err = f.Write(checkedBytes(body)); err != nil {
				t.Fatal(err)
			}
			if err = f.Sync(); err != nil {
				t.Fatal(err)
			}
			if err = f.Close(); err != nil {
				t.Fatal(err)
			}
			os.Exit(81)
		}
		if err = s.Append(testID, raw); err != nil {
			t.Fatal(err)
		}
		os.Exit(82)
	}
	for _, kind := range []string{"grant", "renew", "complete"} {
		for _, mode := range []string{"before", "after"} {
			t.Run(kind+"/"+mode, func(t *testing.T) {
				dir, st := newScheduleTest(t)
				prior := 0
				if kind != "grant" {
					if err := st.Append(testID, json.RawMessage(`{"kind":"grant"}`)); err != nil {
						t.Fatal(err)
					}
					prior++
				}
				if kind == "complete" {
					if err := st.Append(testID, json.RawMessage(`{"kind":"renew"}`)); err != nil {
						t.Fatal(err)
					}
					prior++
				}
				ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
				defer cancel()
				cmd := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestSchedulePublicationCrash$")
				cmd.Env = append(os.Environ(), "P03_SCHEDULE_CHILD_MODE="+mode, "P03_SCHEDULE_CHILD_DIR="+dir, "P03_SCHEDULE_CHILD_KIND="+kind)
				out, err := cmd.CombinedOutput()
				expected := 81
				count := prior
				if mode == "after" {
					expected = 82
					count++
				}
				var exit *exec.ExitError
				if !errors.As(err, &exit) || exit.ExitCode() != expected {
					t.Fatalf("child %v %s", err, out)
				}
				s, err := OpenSchedule(dir)
				if err != nil {
					t.Fatal(err)
				}
				events, err := s.Events(testID)
				if err != nil || len(events) != count {
					t.Fatalf("events %s : %v", events, err)
				}
				if err = s.Append(testID, json.RawMessage(`{"kind":"next"}`)); err != nil {
					t.Fatal(err)
				}
				t.Logf("child exit=%d recovered events=%d", expected, count)
			})
		}
	}
}
