package rpc

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"regexp"
	"strings"
	"sync"
	"testing"
	"time"
)

var taskIDPattern = regexp.MustCompile(`^[0-9a-f]{32}$`)

func mustSubmit(t *testing.T, svc Service, key, payload string) SubmitResult {
	t.Helper()
	res, err := svc.Submit(context.Background(), key, json.RawMessage(payload))
	if err != nil {
		t.Fatalf("Submit(%q, %s): %v", key, payload, err)
	}
	return res
}

func mustGet(t *testing.T, svc Service, taskID string) Task {
	t.Helper()
	task, err := svc.Get(context.Background(), taskID)
	if err != nil {
		t.Fatalf("Get(%q): %v", taskID, err)
	}
	return task
}

// sameJSON reports whether a and b are the same JSON value under the API equality rules.
func sameJSON(t *testing.T, a, b []byte) bool {
	t.Helper()
	av, err := decodeJSONValue(a)
	if err != nil {
		t.Fatalf("decode %s: %v", a, err)
	}
	bv, err := decodeJSONValue(b)
	if err != nil {
		t.Fatalf("decode %s: %v", b, err)
	}
	return reflect.DeepEqual(av, bv)
}

func TestSubmitConcurrentSameKeySamePayload(t *testing.T) {
	svc := NewService()
	const workers = 100
	const key = "order-123"
	const payload = `{"amount":10,"items":["a","b"]}`

	start := make(chan struct{})
	results := make(chan SubmitResult, workers)
	errs := make(chan error, workers)
	var wg sync.WaitGroup
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			res, err := svc.Submit(context.Background(), key, json.RawMessage(payload))
			if err != nil {
				errs <- err
				return
			}
			results <- res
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
		t.Fatal("100 concurrent submits did not finish within 10s")
	}
	close(results)
	close(errs)
	for err := range errs {
		t.Fatalf("unexpected Submit error: %v", err)
	}

	ids := make(map[string]int)
	created := 0
	for res := range results {
		ids[res.TaskID]++
		if res.Created {
			created++
		}
	}
	if len(ids) != 1 {
		t.Fatalf("got %d distinct task IDs, want exactly 1: %v", len(ids), ids)
	}
	if created != 1 {
		t.Fatalf("created=true count = %d, want exactly 1", created)
	}
	var id string
	for id = range ids {
	}
	if !taskIDPattern.MatchString(id) {
		t.Fatalf("task ID %q does not match %s", id, taskIDPattern)
	}
	task := mustGet(t, svc, id)
	if task.TaskID != id || task.Status != "pending" || !sameJSON(t, task.Payload, []byte(payload)) {
		t.Fatalf("Get returned %+v, want pending task with original payload", task)
	}
	c := svc.(*coordinator)
	c.mu.Lock()
	defer c.mu.Unlock()
	if len(c.tasks) != 1 || len(c.bindings) != 1 || len(c.inflight) != 0 {
		t.Fatalf("state = tasks:%d bindings:%d inflight:%d, want 1/1/0", len(c.tasks), len(c.bindings), len(c.inflight))
	}
}

func TestSubmitSameKeyDifferentPayloadConflicts(t *testing.T) {
	svc := NewService()
	first := mustSubmit(t, svc, "order-1", `{"amount":10}`)

	second, err := svc.Submit(context.Background(), "order-1", json.RawMessage(`{"amount":11}`))
	if !errors.Is(err, ErrIdempotencyConflict) {
		t.Fatalf("Submit with different payload: err = %v, want ErrIdempotencyConflict", err)
	}
	if second.TaskID != "" || second.Created {
		t.Fatalf("conflict returned %+v, want zero result", second)
	}
	if got := mustGet(t, svc, first.TaskID); !sameJSON(t, got.Payload, []byte(`{"amount":10}`)) {
		t.Fatalf("payload after conflict = %s, want original", got.Payload)
	}
	again := mustSubmit(t, svc, "order-1", `{"amount":10}`)
	if again.TaskID != first.TaskID || again.Created {
		t.Fatalf("retry with original payload = %+v, want existing task %s", again, first.TaskID)
	}
}

func TestSubmitConcurrentSameKeyDifferentPayloads(t *testing.T) {
	svc := NewService()
	const workers = 64
	type outcome struct {
		res     SubmitResult
		err     error
		payload string
	}
	out := make(chan outcome, workers)
	start := make(chan struct{})
	for i := 0; i < workers; i++ {
		payload := fmt.Sprintf(`{"n":%d}`, i)
		go func() {
			<-start
			res, err := svc.Submit(context.Background(), "shared-key", json.RawMessage(payload))
			out <- outcome{res: res, err: err, payload: payload}
		}()
	}
	close(start)

	var winners []outcome
	conflicts := 0
	deadline := time.After(10 * time.Second)
	for i := 0; i < workers; i++ {
		select {
		case o := <-out:
			switch {
			case o.err == nil:
				if !o.res.Created {
					t.Fatalf("success without Created for unique payload %s", o.payload)
				}
				winners = append(winners, o)
			case errors.Is(o.err, ErrIdempotencyConflict):
				conflicts++
			default:
				t.Fatalf("unexpected Submit error: %v", o.err)
			}
		case <-deadline:
			t.Fatal("concurrent conflicting submits did not finish within 10s")
		}
	}
	if len(winners) != 1 {
		t.Fatalf("successful creators = %d, want exactly 1", len(winners))
	}
	if conflicts != workers-1 {
		t.Fatalf("conflicts = %d, want %d", conflicts, workers-1)
	}
	task := mustGet(t, svc, winners[0].res.TaskID)
	if !sameJSON(t, task.Payload, []byte(winners[0].payload)) {
		t.Fatalf("stored payload = %s, want winner payload %s", task.Payload, winners[0].payload)
	}
	c := svc.(*coordinator)
	c.mu.Lock()
	defer c.mu.Unlock()
	if len(c.tasks) != 1 || len(c.bindings) != 1 || len(c.inflight) != 0 {
		t.Fatalf("state = tasks:%d bindings:%d inflight:%d, want 1/1/0", len(c.tasks), len(c.bindings), len(c.inflight))
	}
}

func TestSubmitPayloadEqualityRules(t *testing.T) {
	cases := []struct {
		name        string
		first       string
		second      string
		samePayload bool
	}{
		{"object key order and whitespace ignored", `{"a":1,"b":[true,null]}`, `{ "b" : [ true , null ] , "a" : 1 }`, true},
		{"string escape compared by decoded value", `"a"`, `"\u0061"`, true},
		{"number literal 1 vs 1.0", `1`, `1.0`, false},
		{"number literal 100 vs 1e2", `100`, `1e2`, false},
		{"array order matters", `[1,2]`, `[2,1]`, false},
		{"nested value differs", `{"x":{"y":1}}`, `{"x":{"y":2}}`, false},
		{"null equals null", `null`, `null`, true},
		{"null differs from false", `null`, `false`, false},
		{"bool equals bool", `true`, `true`, true},
		{"missing object member differs", `{"a":1,"b":2}`, `{"a":1}`, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			svc := NewService()
			first := mustSubmit(t, svc, "k", tc.first)
			res, err := svc.Submit(context.Background(), "k", json.RawMessage(tc.second))
			if tc.samePayload {
				if err != nil {
					t.Fatalf("Submit(%s) after %s: %v, want same payload", tc.second, tc.first, err)
				}
				if res.TaskID != first.TaskID || res.Created {
					t.Fatalf("Submit(%s) = %+v, want existing task %s", tc.second, res, first.TaskID)
				}
				return
			}
			if !errors.Is(err, ErrIdempotencyConflict) {
				t.Fatalf("Submit(%s) after %s: err = %v, want ErrIdempotencyConflict", tc.second, tc.first, err)
			}
			if res.TaskID != "" || res.Created {
				t.Fatalf("conflict returned %+v, want zero result", res)
			}
			if got := mustGet(t, svc, first.TaskID); !sameJSON(t, got.Payload, []byte(tc.first)) {
				t.Fatalf("original payload changed: got %s, want %s", got.Payload, tc.first)
			}
		})
	}
}

func TestSubmitValidation(t *testing.T) {
	svc := NewService()
	ctx := context.Background()

	invalidKeys := []string{"", strings.Repeat("a", 129), strings.Repeat("中", 43)}
	for _, key := range invalidKeys {
		if _, err := svc.Submit(ctx, key, json.RawMessage(`1`)); !errors.Is(err, ErrInvalidRequest) {
			t.Fatalf("Submit with invalid key (len %d): err = %v, want ErrInvalidRequest", len(key), err)
		}
	}

	validKeys := []string{
		"a",
		strings.Repeat("a", 128),
		strings.Repeat("中", 42) + "ab", // 126 + 2 = 128 bytes
	}
	for i, key := range validKeys {
		res, err := svc.Submit(ctx, key, json.RawMessage(`1`))
		if err != nil || !res.Created {
			t.Fatalf("Submit with valid key #%d (len %d): res=%+v err=%v", i, len(key), res, err)
		}
	}

	invalidPayloads := []string{"", "   ", "{", "1 2", `{"a":}`, "nul"}
	for _, payload := range invalidPayloads {
		if _, err := svc.Submit(ctx, "fresh-key", json.RawMessage(payload)); !errors.Is(err, ErrInvalidRequest) {
			t.Fatalf("Submit with invalid payload %q: err = %v, want ErrInvalidRequest", payload, err)
		}
	}
	// Invalid attempts must not bind the key or create a task.
	res, err := svc.Submit(ctx, "fresh-key", json.RawMessage(`{"ok":true}`))
	if err != nil || !res.Created {
		t.Fatalf("Submit after invalid attempts: res=%+v err=%v, want created", res, err)
	}
	// A present JSON null payload is valid.
	nullRes, err := svc.Submit(ctx, "null-key", json.RawMessage(`null`))
	if err != nil || !nullRes.Created {
		t.Fatalf("Submit null payload: res=%+v err=%v, want created", nullRes, err)
	}
	if task := mustGet(t, svc, nullRes.TaskID); string(task.Payload) != "null" {
		t.Fatalf("null payload stored as %q", task.Payload)
	}
}

func TestGetUnknownTask(t *testing.T) {
	svc := NewService()
	for _, id := range []string{"", "does-not-exist", strings.Repeat("0", 32), "../tasks"} {
		task, err := svc.Get(context.Background(), id)
		if !errors.Is(err, ErrTaskNotFound) {
			t.Fatalf("Get(%q): err = %v, want ErrTaskNotFound", id, err)
		}
		if task.TaskID != "" || task.Status != "" || task.Payload != nil {
			t.Fatalf("Get(%q) returned %+v, want zero task", id, task)
		}
	}
}

func TestSubmitCanceledBeforeStartDoesNotWrite(t *testing.T) {
	svc := NewService()
	ctx, cancel := context.WithCancel(context.Background())
	cancel()

	res, err := svc.Submit(ctx, "key-1", json.RawMessage(`{"a":1}`))
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("Submit with canceled context: err = %v, want context.Canceled", err)
	}
	if res.TaskID != "" || res.Created {
		t.Fatalf("Submit with canceled context returned %+v, want zero result", res)
	}
	if _, err := svc.Get(ctx, "whatever"); !errors.Is(err, context.Canceled) {
		t.Fatalf("Get with canceled context: err = %v, want context.Canceled", err)
	}
	c := svc.(*coordinator)
	c.mu.Lock()
	tasks, bindings := len(c.tasks), len(c.bindings)
	c.mu.Unlock()
	if tasks != 0 || bindings != 0 {
		t.Fatalf("canceled submit wrote state: tasks=%d bindings=%d", tasks, bindings)
	}
	// The key was not bound: a fresh submission creates the task.
	ok := mustSubmit(t, svc, "key-1", `{"a":1}`)
	if !ok.Created {
		t.Fatalf("fresh Submit after canceled one = %+v, want created", ok)
	}
}

func TestSubmitCanceledWhileWaitingForKeyExitsBounded(t *testing.T) {
	c := newCoordinator()
	blocker := make(chan struct{})
	c.mu.Lock()
	c.inflight["wait-key"] = blocker
	c.mu.Unlock()
	defer func() {
		c.mu.Lock()
		if ch, ok := c.inflight["wait-key"]; ok {
			delete(c.inflight, "wait-key")
			close(ch)
		}
		c.mu.Unlock()
	}()

	// Already canceled while the key is busy: must not wait at all.
	canceled, cancelNow := context.WithCancel(context.Background())
	cancelNow()
	start := time.Now()
	if _, err := c.Submit(canceled, "wait-key", json.RawMessage(`1`)); !errors.Is(err, context.Canceled) {
		t.Fatalf("pre-canceled Submit: err = %v, want context.Canceled", err)
	}
	if elapsed := time.Since(start); elapsed >= time.Second {
		t.Fatalf("pre-canceled Submit took %v, want < 1s", elapsed)
	}

	// Cancel arrives while actively waiting for the in-flight owner to finish.
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	start = time.Now()
	res, err := c.Submit(ctx, "wait-key", json.RawMessage(`1`))
	elapsed := time.Since(start)
	if !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("waiting Submit: err = %v, want context.DeadlineExceeded", err)
	}
	if res.TaskID != "" || res.Created {
		t.Fatalf("waiting Submit returned %+v, want zero result", res)
	}
	if elapsed >= time.Second {
		t.Fatalf("canceled waiting Submit took %v, want < 1s", elapsed)
	}

	c.mu.Lock()
	defer c.mu.Unlock()
	if len(c.tasks) != 0 || len(c.bindings) != 0 {
		t.Fatalf("canceled wait wrote state: tasks=%d bindings=%d", len(c.tasks), len(c.bindings))
	}
	if c.inflight["wait-key"] != blocker {
		t.Fatal("canceled waiter replaced or removed the owner's inflight marker")
	}
}

func TestSubmitAfterCommitCancelDoesNotRollback(t *testing.T) {
	svc := NewService()
	ctx, cancel := context.WithCancel(context.Background())
	res, err := svc.Submit(ctx, "k", json.RawMessage(`{"v":1}`))
	if err != nil || !res.Created {
		t.Fatalf("Submit before cancel: res=%+v err=%v, want created", res, err)
	}
	cancel()

	if _, err := svc.Get(ctx, res.TaskID); !errors.Is(err, context.Canceled) {
		t.Fatalf("Get with canceled context: err = %v, want context.Canceled", err)
	}
	task := mustGet(t, svc, res.TaskID)
	if !sameJSON(t, task.Payload, []byte(`{"v":1}`)) {
		t.Fatalf("task payload after cancel = %s, want original", task.Payload)
	}
	again := mustSubmit(t, svc, "k", `{"v":1}`)
	if again.TaskID != res.TaskID || again.Created {
		t.Fatalf("retry after commit+cancel = %+v, want existing task %s", again, res.TaskID)
	}
}

func TestTaskIDsAreOpaqueAndUnique(t *testing.T) {
	svc := NewService()
	seen := make(map[string]struct{})
	for i := 0; i < 100; i++ {
		res := mustSubmit(t, svc, fmt.Sprintf("key-%d", i), `{"n":1}`)
		if !taskIDPattern.MatchString(res.TaskID) {
			t.Fatalf("task ID %q does not match %s", res.TaskID, taskIDPattern)
		}
		if _, dup := seen[res.TaskID]; dup {
			t.Fatalf("duplicate task ID %q", res.TaskID)
		}
		seen[res.TaskID] = struct{}{}
	}
}
