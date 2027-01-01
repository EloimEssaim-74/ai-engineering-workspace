package tests

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"distributed-backend/internal/rpc"
)

func openTasks(t *testing.T, dir string) rpc.Service {
	t.Helper()
	svc, err := rpc.OpenService(dir)
	if err != nil {
		t.Fatal(err)
	}
	return svc
}

// The final context check runs after Sync and Close, before publication.
// An exit here bypasses all deferred cleanup. No production failpoints.
type stagedExit struct {
	context.Context
	dir string
}

func (c stagedExit) Err() error {
	entries, err := os.ReadDir(c.dir)
	if err != nil {
		panic(err)
	}
	for _, e := range entries {
		if strings.HasPrefix(e.Name(), ".stage-") {
			os.Exit(81)
		}
	}
	return c.Context.Err()
}

type crashService struct {
	rpc.Service
	dir, mode string
}

func (s crashService) Submit(ctx context.Context, key string, payload json.RawMessage) (rpc.SubmitResult, error) {
	if s.mode == "before" {
		ctx = stagedExit{ctx, s.dir}
	}
	r, err := s.Service.Submit(ctx, key, payload)
	if s.mode == "after" && err == nil && r.Created {
		fmt.Println(r.TaskID) // observation on the test pipe, not an HTTP response
		os.Exit(82)
	}
	return r, err
}

func TestCrashWindow(t *testing.T) {
	if mode := os.Getenv("P03_TEST_CRASH"); mode != "" {
		dir := os.Getenv("P03_TEST_DIR")
		svc := crashService{openTasks(t, dir), dir, mode}
		srv := httptest.NewServer(rpc.NewHandler(svc))
		defer srv.Close()
		resp, err := srv.Client().Post(srv.URL+"/v1/tasks", "application/json", strings.NewReader(`{"idempotency_key":"new","payload":1}`))
		if err == nil {
			resp.Body.Close()
		}
		t.Fatalf("failpoint missed: %v", err)
	}
	for _, mode := range []string{"before", "after"} {
		t.Run(mode, func(t *testing.T) {
			dir := t.TempDir()
			old, err := openTasks(t, dir).Submit(t.Context(), "old", []byte("null"))
			if err != nil || !old.Created {
				t.Fatal(old, err)
			}
			ctx, cancel := context.WithTimeout(t.Context(), 20*time.Second)
			defer cancel()
			cmd := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestCrashWindow$")
			cmd.Env = append(os.Environ(), "P03_TEST_CRASH="+mode, "P03_TEST_DIR="+dir)
			out, err := cmd.CombinedOutput()
			want := 81
			if mode == "after" {
				want = 82
			}
			var exit *exec.ExitError
			if !errors.As(err, &exit) || exit.ExitCode() != want {
				t.Fatalf("exit %v output %s", err, out)
			}
			id := strings.TrimSpace(string(out))
			t.Logf("child exit=%d acknowledged=%s published=%q", want, old.TaskID, id)
			for round := 0; round < 3; round++ {
				svc := openTasks(t, dir)
				prior, err := svc.Submit(t.Context(), "old", []byte("null"))
				if err != nil || prior.Created || prior.TaskID != old.TaskID {
					t.Fatal(prior, err)
				}
				if mode == "before" && round == 0 {
					files, err := filepath.Glob(filepath.Join(dir, "*.task"))
					if err != nil || len(files) != 1 {
						t.Fatal(files, err)
					}
				}
				r, err := svc.Submit(t.Context(), "new", []byte("1"))
				if err != nil || r.Created != (mode == "before" && round == 0) {
					t.Fatal(r, err)
				}
				if r.Created {
					id = r.TaskID
				}
				if r.TaskID != id {
					t.Fatal(r, id)
				}
				t.Logf("reopen=%d retry=%s created=%v", round+1, r.TaskID, r.Created)
			}
		})
	}
}

func TestConcurrentRestart(t *testing.T) {
	dir := t.TempDir()
	svc := openTasks(t, dir)
	const n = 100
	results := make(chan rpc.SubmitResult, n)
	start := make(chan struct{})
	for range n {
		go func() {
			<-start
			r, err := svc.Submit(t.Context(), "key", []byte(`{"b":2,"a":1}`))
			if err != nil {
				t.Error(err)
			}
			results <- r
		}()
	}
	close(start)
	created := 0
	var id string
	for range n {
		r := <-results
		if id == "" {
			id = r.TaskID
		}
		if id == "" || r.TaskID != id {
			t.Fatal(r)
		}
		if r.Created {
			created++
		}
	}
	if created != 1 {
		t.Fatal(created)
	}
	svc = openTasks(t, dir)
	server := httptest.NewServer(rpc.NewHandler(svc))
	defer server.Close()
	resp, err := server.Client().Post(server.URL+"/v1/tasks", "application/json", strings.NewReader(`{"idempotency_key":"key","payload":{"a":1.0,"b":2}}`))
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusConflict {
		t.Fatal(resp.Status)
	}
	retry, err := svc.Submit(t.Context(), "key", []byte(`{"a":1,"b":2}`))
	if err != nil || retry.Created || retry.TaskID != id {
		t.Fatal(retry, err)
	}
	task, err := openTasks(t, dir).Get(t.Context(), id)
	if err != nil || string(task.Payload) != `{"b":2,"a":1}` {
		t.Fatal(task, err)
	}
	t.Logf("requests=%d created=%d conflict=%d id=%s", n, created, resp.StatusCode, id)
}

func TestLostResponse(t *testing.T) {
	dir := t.TempDir()
	svc := openTasks(t, dir)
	handler := rpc.NewHandler(svc)
	sent := make(chan rpc.SubmitResult, 1)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, r)
		var result rpc.SubmitResult
		if err := json.Unmarshal(rec.Body.Bytes(), &result); err != nil {
			t.Error(err)
		}
		sent <- result
		panic(http.ErrAbortHandler) // close connection without forwarding the successful response
	}))
	defer srv.Close()
	resp, err := srv.Client().Post(srv.URL+"/v1/tasks", "application/json", strings.NewReader(`{"idempotency_key":"lost","payload":null}`))
	if err == nil {
		resp.Body.Close()
		t.Fatal("expected dropped response")
	}
	select {
	case first := <-sent:
		retry, err := openTasks(t, dir).Submit(t.Context(), "lost", []byte("null"))
		if err != nil || !first.Created || retry.Created || retry.TaskID != first.TaskID {
			t.Fatal(first, retry, err)
		}
		t.Logf("lost HTTP response, recovered %s", retry.TaskID)
	case <-time.After(5 * time.Second):
		t.Fatal("request never committed")
	}
}
