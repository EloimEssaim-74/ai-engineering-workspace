package rpc

import (
	"distributed-backend/internal/scheduler"
	"distributed-backend/internal/storage"
	"encoding/json"
	"path/filepath"
	"testing"
	"time"
)

// Structural publication windows are exercised by subprocesses in storage;
// here use the corresponding valid domain histories to check startup decisions.
func TestEventRecoveryWindows(t *testing.T) {
	for _, kind := range []string{"grant", "renew", "complete"} {
		for _, published := range []bool{false, true} {
			name := kind + "/before"
			if published {
				name = kind + "/after"
			}
			t.Run(name, func(t *testing.T) {
				root := filepath.Join(t.TempDir(), "schedule")
				if err := storage.Migrate("", root); err != nil {
					t.Fatal(err)
				}
				st, err := storage.OpenSchedule(root)
				if err != nil {
					t.Fatal(err)
				}
				svc, err := OpenService(st.TasksDir())
				if err != nil {
					t.Fatal(err)
				}
				r, err := svc.Submit(t.Context(), "k", []byte("1"))
				if err != nil {
					t.Fatal(err)
				}
				if _, err = st.AdvanceEpoch(); err != nil {
					t.Fatal(err)
				}
				fence := scheduler.Fence{TaskID: r.TaskID, Epoch: 1, Attempt: 1, SessionID: "session"}
				grant := scheduler.Event{Fence: fence, Kind: "grant", ClaimSeq: 1, Until: int64(scheduler.Lease)}
				renew := grant
				renew.Kind = "renew"
				renew.At = int64(3 * time.Second)
				renew.Until = int64(13 * time.Second)
				renew.RenewSeq = 1
				complete := renew
				complete.Kind = "complete"
				complete.At = int64(4 * time.Second)
				complete.Result = []byte("42")
				events := []scheduler.Event{grant, renew, complete}
				n := map[string]int{"grant": 0, "renew": 1, "complete": 2}[kind]
				if published {
					n++
				}
				for _, e := range events[:n] {
					b, _ := json.Marshal(e)
					if err = st.Append(r.TaskID, b); err != nil {
						t.Fatal(err)
					}
				}
				s, err := OpenScheduling(root, "register", "query")
				if err != nil {
					t.Fatal(err)
				}
				v, err := s.c.Get(r.TaskID)
				if err != nil {
					t.Fatal(err)
				}
				if n == 3 {
					if v.State != "completed" || string(v.Result) != "42" {
						t.Fatal(v)
					}
				} else {
					if v.State != "pending" {
						t.Fatal(v)
					}
					reg, _ := s.c.Register("b")
					g, err := s.c.Claim(reg.Epoch, reg.SessionID, reg.Token, 1)
					if err != nil || g.Epoch != 2 || g.Attempt != uint64(1+min(n, 1)) {
						t.Fatal(g, err)
					}
				}
			})
		}
	}
}
func TestRejectIllegalTerminalHistory(t *testing.T) {
	root := filepath.Join(t.TempDir(), "schedule")
	if err := storage.Migrate("", root); err != nil {
		t.Fatal(err)
	}
	st, err := storage.OpenSchedule(root)
	if err != nil {
		t.Fatal(err)
	}
	svc, err := OpenService(st.TasksDir())
	if err != nil {
		t.Fatal(err)
	}
	r, err := svc.Submit(t.Context(), "k", []byte("1"))
	if err != nil {
		t.Fatal(err)
	}
	if _, err = st.AdvanceEpoch(); err != nil {
		t.Fatal(err)
	}
	f := scheduler.Fence{TaskID: r.TaskID, Epoch: 1, Attempt: 1, SessionID: "s"}
	g := scheduler.Event{Fence: f, Kind: "grant", ClaimSeq: 1, Until: int64(scheduler.Lease)}
	end := g
	end.Kind = "complete"
	end.Result = []byte("1")
	for _, e := range []scheduler.Event{g, end, end} {
		b, _ := json.Marshal(e)
		if err = st.Append(r.TaskID, b); err != nil {
			t.Fatal(err)
		}
	}
	if _, err = OpenScheduling(root, "r", "q"); err == nil {
		t.Fatal("terminal history mutation accepted")
	}
}
