package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"log"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"
)

func TestValidateEndpoint(t *testing.T) {
	for _, input := range []string{"http://127.0.0.1:8080", "http://localhost:8080/", "http://[::1]:8080"} {
		if _, err := validateEndpoint(input); err != nil {
			t.Errorf("%s: %v", input, err)
		}
	}
	for _, input := range []string{"http://example.com/", "https://localhost", "http://localhost/v2", "http://user@localhost", "ftp://localhost", "http://localhost?x=1"} {
		if _, err := validateEndpoint(input); err == nil {
			t.Errorf("accepted invalid endpoint %s", input)
		}
	}
}

func dropResponse(t *testing.T, w http.ResponseWriter) {
	t.Helper()
	h, ok := w.(http.Hijacker)
	if !ok {
		t.Error("test does not support hijacking")
		w.WriteHeader(500)
		return
	}
	conn, _, err := h.Hijack()
	if err != nil {
		t.Errorf("hijack: %v", err)
		return
	}
	_ = conn.Close()
}

func respond(t *testing.T, w http.ResponseWriter, body any) {
	t.Helper()
	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(body); err != nil {
		t.Errorf("respond: %v", err)
	}
}

func TestWorkerRetriesClaimAndQueriesLostCompletion(t *testing.T) {
	var mu sync.Mutex
	var logs bytes.Buffer
	var claims, registrations, completions, queries int
	var instance string
	completed := make(chan struct{})
	srv := httptest.NewServer(http.HandlerFunc(func(out http.ResponseWriter, req *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		if req.Method == http.MethodGet {
			if req.URL.Path != "/v2/tasks/task-1" || req.Header.Get("Authorization") != "Bearer read" {
				t.Errorf("unexpected query: %s", req.URL.Path)
			}
			queries++
			respond(t, out, taskView{State: "completed", Attempt: "1", WinningEpoch: "7", Result: json.RawMessage(`{"x":1.0}`)})
			return
		}
		var body map[string]json.RawMessage
		if err := json.NewDecoder(req.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
		}
		asString := func(k string) string {
			var value string
			_ = json.Unmarshal(body[k], &value)
			return value
		}
		if req.URL.Path == "/v2/workers/register" {
			if req.Header.Get("Authorization") != "Bearer reg" {
				t.Error("wrong registration credential")
			}
			registrations++
			if registrations == 1 {
				instance = asString("instance_id")
				dropResponse(t, out)
				return
			}
			if instance == "" || instance != asString("instance_id") {
				t.Error("registration did not preserve instance ID")
			}
			respond(t, out, registration{"7", "session-1", "session-token", 2000, 10000})
			return
		}
		if req.Header.Get("Authorization") != "Bearer session-token" || asString("epoch") != "7" || asString("session_id") != "session-1" {
			t.Error("missing session binding")
		}
		switch req.URL.Path {
		case "/v2/claims":
			claims++
			if claims == 1 {
				if asString("claim_seq") != "1" {
					t.Error("first claim sequence must equal 1")
				}
				dropResponse(t, out)
				return
			}
			if claims == 2 {
				if asString("claim_seq") != "1" {
					t.Error("claim sequence changed after response loss")
				}
				respond(t, out, assignment{"task-1", "7", "1", "session-1", json.RawMessage(`{"x":1.0}`), 9000, "1"})
				return
			}
			if asString("claim_seq") != "2" || queries != 1 {
				t.Errorf("second pull before confirmed result, seq=%s queries=%d", asString("claim_seq"), queries)
			}
			out.WriteHeader(http.StatusNoContent)
			if claims == 3 {
				close(completed)
			}
		case "/v2/completions":
			completions++
			if asString("attempt") != "1" || asString("task_id") != "task-1" || string(body["result"]) != `{"x":1.0}` {
				t.Error("completion changed assignment or result")
			}
			dropResponse(t, out)
		case "/v2/workers/heartbeat":
			respond(t, out, map[string]bool{"ok": true})
		default:
			t.Errorf("unexpected path %s", req.URL.Path)
			out.WriteHeader(404)
		}
	}))
	defer srv.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	w := worker{base: srv.URL, registerToken: "reg", queryToken: "read", client: srv.Client(), logger: log.New(&logs, "", 0)}
	done := make(chan error, 1)
	go func() { done <- w.run(ctx) }()
	select {
	case <-completed:
		cancel()
	case <-ctx.Done():
		t.Error("worker never returned to polling")
	}
	if err := <-done; err != nil {
		t.Fatal(err)
	}
	mu.Lock()
	defer mu.Unlock()
	if registrations != 2 || claims < 3 || completions != 1 || queries != 1 {
		t.Fatalf("registration=%d claim=%d complete=%d query=%d", registrations, claims, completions, queries)
	}
	if bytes.Count(logs.Bytes(), []byte("executing task=task-1")) != 1 || !bytes.Contains(logs.Bytes(), []byte("confirmed=query")) {
		t.Error("worker duplicated execution or failed to confirm completion")
	}
}

func TestRenewRetryPreservesSequence(t *testing.T) {
	var mu sync.Mutex
	var attempts int
	srv := httptest.NewServer(http.HandlerFunc(func(out http.ResponseWriter, req *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		attempts++
		var body map[string]string
		if err := json.NewDecoder(req.Body).Decode(&body); err != nil {
			t.Errorf("decode renewal: %v", err)
		}
		if req.URL.Path != "/v2/leases/renew" || body["renew_seq"] != "1" || body["attempt"] != "2" {
			t.Error("incorrect renewal retry")
		}
		if attempts == 1 {
			out.WriteHeader(http.StatusServiceUnavailable)
			return
		}
		respond(t, out, renewal{Remaining: 1200, RenewNext: "2"})
	}))
	defer srv.Close()
	w := worker{base: srv.URL, client: srv.Client(), logger: log.New(io.Discard, "", 0)}
	reg := registration{Epoch: "7", SessionID: "s", Token: "token"}
	a := assignment{TaskID: "a", Attempt: "2", RenewNext: "1"}
	body := boundBody(reg, a)
	body["renew_seq"] = a.RenewNext
	deadline := time.Now().Add(3 * time.Second)
	before := deadline
	if err := w.retryRenew(context.Background(), reg, &a, body, &deadline); err != nil {
		t.Fatal(err)
	}
	mu.Lock()
	defer mu.Unlock()
	if attempts != 2 || a.RenewNext != "2" || deadline.After(before) {
		t.Fatalf("attempts=%d next=%s deadline=%v", attempts, a.RenewNext, deadline)
	}
}

func TestExpiredLocalAssignmentDoesNotExecute(t *testing.T) {
	var logBuffer bytes.Buffer
	w := worker{logger: log.New(&logBuffer, "", 0)}
	err := w.execute(context.Background(), registration{}, assignment{Remaining: 1}, time.Now().Add(-time.Second))
	if err == nil || logBuffer.Len() != 0 {
		t.Fatal("worker started an assignment with no confirmed remaining time")
	}
}

func TestResultJSONNumberLexemes(t *testing.T) {
	if equalJSON(json.RawMessage(`1`), json.RawMessage(`1.0`)) {
		t.Fatal("number spelling must be preserved")
	}
	if !equalJSON(json.RawMessage(`{"b":null,"a":1.0}`), json.RawMessage(`{"a":1.0,"b":null}`)) {
		t.Fatal("object order should not affect equality")
	}
}
