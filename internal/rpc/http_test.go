package rpc

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

func postTask(h http.Handler, body string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(http.MethodPost, "/v1/tasks", strings.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func getTask(h http.Handler, target string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(http.MethodGet, target, nil)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func decodeSubmitResponse(t *testing.T, rec *httptest.ResponseRecorder) submitResponse {
	t.Helper()
	var res submitResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &res); err != nil {
		t.Fatalf("decode submit response %q: %v", rec.Body.String(), err)
	}
	return res
}

func decodeTaskResponse(t *testing.T, rec *httptest.ResponseRecorder) Task {
	t.Helper()
	var task Task
	if err := json.Unmarshal(rec.Body.Bytes(), &task); err != nil {
		t.Fatalf("decode task response %q: %v", rec.Body.String(), err)
	}
	return task
}

func decodeErrorCode(t *testing.T, body []byte) string {
	t.Helper()
	var env errorEnvelope
	if err := json.Unmarshal(body, &env); err != nil {
		t.Fatalf("decode error body %q: %v", string(body), err)
	}
	return env.Error.Code
}

func TestHTTPSubmitAndGet(t *testing.T) {
	h := NewHandler(NewService())
	rec := postTask(h, `{"idempotency_key":"k-1","payload":{"amount":10}}`)
	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200; body=%s", rec.Code, rec.Body.String())
	}
	if ct := rec.Header().Get("Content-Type"); ct != contentTypeJSON {
		t.Fatalf("Content-Type = %q, want %q", ct, contentTypeJSON)
	}
	first := decodeSubmitResponse(t, rec)
	if !first.Created || !taskIDPattern.MatchString(first.TaskID) {
		t.Fatalf("first submit = %+v, want created task with 32-hex ID", first)
	}

	// Duplicate with different field order and payload whitespace.
	rec = postTask(h, `{"payload": {"amount": 10}, "idempotency_key": "k-1"}`)
	if rec.Code != http.StatusOK {
		t.Fatalf("duplicate status = %d, want 200; body=%s", rec.Code, rec.Body.String())
	}
	dup := decodeSubmitResponse(t, rec)
	if dup.TaskID != first.TaskID || dup.Created {
		t.Fatalf("duplicate = %+v, want same ID %s with created=false", dup, first.TaskID)
	}

	rec = getTask(h, "/v1/tasks/"+first.TaskID)
	if rec.Code != http.StatusOK {
		t.Fatalf("get status = %d, want 200; body=%s", rec.Code, rec.Body.String())
	}
	if ct := rec.Header().Get("Content-Type"); ct != contentTypeJSON {
		t.Fatalf("get Content-Type = %q, want %q", ct, contentTypeJSON)
	}
	task := decodeTaskResponse(t, rec)
	if task.TaskID != first.TaskID || task.Status != "pending" || !sameJSON(t, task.Payload, []byte(`{"amount":10}`)) {
		t.Fatalf("get = %+v, want pending task with original payload", task)
	}
}

func TestHTTPConflictDoesNotRewriteOriginal(t *testing.T) {
	h := NewHandler(NewService())
	created := decodeSubmitResponse(t, postTask(h, `{"idempotency_key":"k","payload":{"v":1}}`))
	if !created.Created {
		t.Fatal("first submit was not created")
	}
	rec := postTask(h, `{"idempotency_key":"k","payload":{"v":2}}`)
	if rec.Code != http.StatusConflict {
		t.Fatalf("conflict status = %d, want 409; body=%s", rec.Code, rec.Body.String())
	}
	if code := decodeErrorCode(t, rec.Body.Bytes()); code != "IDEMPOTENCY_CONFLICT" {
		t.Fatalf("conflict code = %q, want IDEMPOTENCY_CONFLICT", code)
	}
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(rec.Body.Bytes(), &raw); err != nil {
		t.Fatalf("decode conflict body: %v", err)
	}
	if _, exists := raw["task_id"]; exists {
		t.Fatalf("conflict body leaks task_id: %s", rec.Body.String())
	}
	got := getTask(h, "/v1/tasks/"+created.TaskID)
	if got.Code != http.StatusOK {
		t.Fatalf("get after conflict status = %d; body=%s", got.Code, got.Body.String())
	}
	task := decodeTaskResponse(t, got)
	if !sameJSON(t, task.Payload, []byte(`{"v":1}`)) {
		t.Fatalf("original payload rewritten: %s", task.Payload)
	}
	again := decodeSubmitResponse(t, postTask(h, `{"idempotency_key":"k","payload":{"v":1}}`))
	if again.Created || again.TaskID != created.TaskID {
		t.Fatalf("retry original payload = %+v, want existing task %s", again, created.TaskID)
	}
}

func TestHTTPErrorsRoutingAndMethods(t *testing.T) {
	h := NewHandler(NewService())
	cases := []struct {
		name         string
		method       string
		target       string
		wantStatus   int
		wantCode     string
		wantAllowHdr string
	}{
		{"GET on submit path", http.MethodGet, "/v1/tasks", http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", http.MethodPost},
		{"POST on task path", http.MethodPost, "/v1/tasks/abc", http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", http.MethodGet},
		{"DELETE on submit path", http.MethodDelete, "/v1/tasks", http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", http.MethodPost},
		{"unknown path GET", http.MethodGet, "/v1/unknown", http.StatusNotFound, "NOT_FOUND", ""},
		{"unknown path POST", http.MethodPost, "/v1/unknown", http.StatusNotFound, "NOT_FOUND", ""},
		{"unknown task", http.MethodGet, "/v1/tasks/" + strings.Repeat("0", 32), http.StatusNotFound, "TASK_NOT_FOUND", ""},
		{"malformed task ID", http.MethodGet, "/v1/tasks/not-a-task-id", http.StatusNotFound, "TASK_NOT_FOUND", ""},
		{"empty task ID", http.MethodGet, "/v1/tasks/", http.StatusNotFound, "TASK_NOT_FOUND", ""},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			rec := httptest.NewRecorder()
			h.ServeHTTP(rec, httptest.NewRequest(tc.method, tc.target, nil))
			if rec.Code != tc.wantStatus {
				t.Fatalf("status = %d, want %d; body=%s", rec.Code, tc.wantStatus, rec.Body.String())
			}
			if ct := rec.Header().Get("Content-Type"); ct != contentTypeJSON {
				t.Fatalf("Content-Type = %q, want %q", ct, contentTypeJSON)
			}
			if tc.wantAllowHdr != "" && rec.Header().Get("Allow") != tc.wantAllowHdr {
				t.Fatalf("Allow = %q, want %q", rec.Header().Get("Allow"), tc.wantAllowHdr)
			}
			if code := decodeErrorCode(t, rec.Body.Bytes()); code != tc.wantCode {
				t.Fatalf("code = %q, want %q", code, tc.wantCode)
			}
		})
	}
}

func TestHTTPInvalidRequests(t *testing.T) {
	h := NewHandler(NewService())
	cases := []struct {
		name string
		body string
	}{
		{"empty body", ``},
		{"malformed JSON", `{"idempotency_key":"k"`},
		{"top-level array", `[]`},
		{"top-level null", `null`},
		{"missing key", `{"payload":1}`},
		{"missing payload", `{"idempotency_key":"k"}`},
		{"unknown field", `{"idempotency_key":"k","payload":1,"extra":2}`},
		{"case-variant field", `{"idempotency_key":"k","Payload":1}`},
		{"trailing data", `{"idempotency_key":"k","payload":1} {"x":2}`},
		{"key wrong type", `{"idempotency_key":7,"payload":1}`},
		{"key null", `{"idempotency_key":null,"payload":1}`},
		{"empty key", `{"idempotency_key":"","payload":1}`},
		{"key too long", fmt.Sprintf(`{"idempotency_key":%q,"payload":1}`, strings.Repeat("a", 129))},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			rec := postTask(h, tc.body)
			if rec.Code != http.StatusBadRequest {
				t.Fatalf("status = %d, want 400; body=%s", rec.Code, rec.Body.String())
			}
			if code := decodeErrorCode(t, rec.Body.Bytes()); code != "INVALID_REQUEST" {
				t.Fatalf("code = %q, want INVALID_REQUEST", code)
			}
		})
	}
	// Invalid attempts must not occupy any key or create a task.
	rec := postTask(h, `{"idempotency_key":"fresh","payload":{"ok":true}}`)
	if rec.Code != http.StatusOK {
		t.Fatalf("valid submit after invalid bodies: status=%d body=%s", rec.Code, rec.Body.String())
	}
	if res := decodeSubmitResponse(t, rec); !res.Created {
		t.Fatalf("valid submit after invalid bodies = %+v, want created", res)
	}
}

func TestHTTPConcurrentSameKeySamePayload(t *testing.T) {
	h := NewHandler(NewService())
	const workers = 100
	const body = `{"idempotency_key":"hot-key","payload":{"amount":10,"tags":["a","b"]}}`

	type result struct {
		status int
		body   []byte
	}
	results := make(chan result, workers)
	start := make(chan struct{})
	var wg sync.WaitGroup
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			rec := postTask(h, body)
			results <- result{status: rec.Code, body: append([]byte(nil), rec.Body.Bytes()...)}
		}()
	}
	close(start)
	done := make(chan struct{})
	go func() {
		wg.Wait()
		close(done)
	}()
	select {
	case <-done:
	case <-time.After(10 * time.Second):
		t.Fatal("concurrent HTTP submits did not finish within 10s")
	}
	close(results)

	ids := make(map[string]int)
	created := 0
	for r := range results {
		if r.status != http.StatusOK {
			t.Fatalf("status = %d, want 200; body=%s", r.status, r.body)
		}
		var res submitResponse
		if err := json.Unmarshal(r.body, &res); err != nil {
			t.Fatalf("decode %s: %v", r.body, err)
		}
		ids[res.TaskID]++
		if res.Created {
			created++
		}
	}
	if len(ids) != 1 {
		t.Fatalf("got %d distinct task IDs, want exactly 1", len(ids))
	}
	if created != 1 {
		t.Fatalf("created=true count = %d, want exactly 1", created)
	}
	for id := range ids {
		rec := getTask(h, "/v1/tasks/"+id)
		if rec.Code != http.StatusOK {
			t.Fatalf("get created task: status=%d body=%s", rec.Code, rec.Body.String())
		}
		task := decodeTaskResponse(t, rec)
		if task.TaskID != id || !sameJSON(t, task.Payload, []byte(`{"amount":10,"tags":["a","b"]}`)) {
			t.Fatalf("get created task = %+v", task)
		}
	}
}

func TestHTTPHandlerCanceledContextDoesNotCommit(t *testing.T) {
	svc := NewService()
	h := NewHandler(svc)
	ctx, cancel := context.WithCancel(context.Background())
	cancel()

	req := httptest.NewRequest(http.MethodPost, "/v1/tasks", strings.NewReader(`{"idempotency_key":"cancel-key","payload":{"x":1}}`)).WithContext(ctx)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code == http.StatusOK {
		t.Fatalf("canceled request unexpectedly succeeded: %s", rec.Body.String())
	}
	c := svc.(*coordinator)
	c.mu.Lock()
	tasks := len(c.tasks)
	c.mu.Unlock()
	if tasks != 0 {
		t.Fatalf("canceled HTTP submit created %d task(s)", tasks)
	}
	// The same key is still free and works normally afterward.
	ok := postTask(h, `{"idempotency_key":"cancel-key","payload":{"x":1}}`)
	if ok.Code != http.StatusOK {
		t.Fatalf("valid submit after canceled one: status=%d body=%s", ok.Code, ok.Body.String())
	}
	if res := decodeSubmitResponse(t, ok); !res.Created {
		t.Fatalf("valid submit after canceled one = %+v, want created", res)
	}
}
