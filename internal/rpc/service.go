// Package rpc provides in-memory and persistent task coordinators.
package rpc

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"reflect"
	"sync"
	"unicode/utf8"

	"distributed-backend/internal/storage"
)

const (
	statusPending = "pending"
	maxKeyBytes   = 128
	taskIDBytes   = 16
)

var (
	// ErrInvalidRequest reports a malformed submission: an invalid idempotency key
	// or a payload that is not a single valid JSON value.
	ErrInvalidRequest = errors.New("rpc: invalid request")
	// ErrIdempotencyConflict reports reuse of an idempotency key with a payload
	// that differs from the one bound to that key.
	ErrIdempotencyConflict = errors.New("rpc: idempotency key is already bound to a different payload")
	// ErrTaskNotFound reports a Get for an unknown task ID.
	ErrTaskNotFound = errors.New("rpc: task not found")
)

// SubmitResult is returned by Service.Submit. Created is true only for the call
// that created the task; later calls with the same key and equal payload get the
// same TaskID with Created=false.
type SubmitResult struct {
	TaskID  string `json:"task_id"`
	Created bool   `json:"created"`
}

// Task is the coordinator's view of an accepted task.
type Task struct {
	TaskID  string          `json:"task_id"`
	Status  string          `json:"status"`
	Payload json.RawMessage `json:"payload"`
}

// Service is the transport-independent M01 protocol from docs/api.md.
type Service interface {
	Submit(ctx context.Context, key string, payload json.RawMessage) (SubmitResult, error)
	Get(ctx context.Context, taskID string) (Task, error)
}

// binding records the first payload committed for a key and the task it created.
type binding struct {
	taskID  string
	payload any
}

// coordinator publishes in memory after optional journal commit.
//
// Locking discipline:
//   - mu guards tasks, bindings and inflight.
//   - The check-and-insert for a key happens atomically under mu.
//   - While a key is being committed, its inflight channel lets other requests
//     for the same key wait in a context-aware select instead of blocking.
type coordinator struct {
	journal  *storage.Journal
	mu       sync.Mutex
	tasks    map[string]Task
	bindings map[string]binding
	inflight map[string]chan struct{}
}

// NewService returns an empty in-memory coordinator.
func NewService() Service {
	return newCoordinator()
}

func newCoordinator() *coordinator {
	return &coordinator{
		tasks:    make(map[string]Task),
		bindings: make(map[string]binding),
		inflight: make(map[string]chan struct{}),
	}
}

// OpenService rebuilds both indexes before exposing any recovered state.
func OpenService(dir string) (Service, error) {
	c := newCoordinator()
	j, err := storage.Open(dir, func(r storage.Record) error {
		raw, err := hex.DecodeString(r.ID)
		if err != nil || len(raw) != taskIDBytes || hex.EncodeToString(raw) != r.ID || !validKey(r.Key) {
			return errors.New("invalid task identity")
		}
		value, err := decodeJSONValue(r.Payload)
		if err != nil {
			return err
		}
		if _, ok := c.tasks[r.ID]; ok {
			return errors.New("duplicate task id")
		}
		c.tasks[r.ID] = Task{TaskID: r.ID, Status: statusPending, Payload: r.Payload}
		c.bindings[r.Key] = binding{taskID: r.ID, payload: value}
		return nil
	})
	if err != nil {
		return nil, err
	}
	c.journal = j
	return c, nil
}

func validKey(key string) bool {
	return len(key) > 0 && len(key) <= maxKeyBytes && utf8.ValidString(key)
}

// Submit atomically binds key to payload or reuses the existing binding.
//
// Cancellation semantics (docs/api.md section 6):
//   - A context already done, or canceled before the final pre-publication check, makes Submit return ctx.Err() without writing state.
//   - A waiter for a key currently being committed leaves through ctx.Done()
//     within a bound; it never blocks on the owner's lifetime.
//   - Once the task is committed, a later cancellation does not roll it back.
func (c *coordinator) Submit(ctx context.Context, key string, payload json.RawMessage) (SubmitResult, error) {
	if err := ctx.Err(); err != nil {
		return SubmitResult{}, err
	}
	if !validKey(key) {
		return SubmitResult{}, fmt.Errorf("%w: idempotency key must be 1-%d bytes", ErrInvalidRequest, maxKeyBytes)
	}
	value, err := decodeJSONValue(payload)
	if err != nil {
		return SubmitResult{}, err
	}
	// Keep a private copy so a caller reusing its buffer cannot mutate stored state.
	stored := append(json.RawMessage(nil), payload...)

	for {
		if err := ctx.Err(); err != nil {
			return SubmitResult{}, err
		}
		c.mu.Lock()
		if err := ctx.Err(); err != nil {
			c.mu.Unlock()
			return SubmitResult{}, err
		}
		if b, ok := c.bindings[key]; ok {
			c.mu.Unlock()
			if reflect.DeepEqual(b.payload, value) {
				return SubmitResult{TaskID: b.taskID, Created: false}, nil
			}
			return SubmitResult{}, ErrIdempotencyConflict
		}
		if wait, ok := c.inflight[key]; ok {
			c.mu.Unlock()
			select {
			case <-wait:
				continue
			case <-ctx.Done():
				return SubmitResult{}, ctx.Err()
			}
		}
		// Become the owner of this key until the commit below or an abort.
		wait := make(chan struct{})
		c.inflight[key] = wait
		c.mu.Unlock()

		id, idErr := c.newTaskID()
		if idErr != nil {
			c.finish(key, wait)
			return SubmitResult{}, fmt.Errorf("rpc: generate task id: %w", idErr)
		}

		// Disk I/O must not block canceled waiters. After publication both
		// indexes must be installed even if the client has disconnected.
		if c.journal != nil {
			if err := c.journal.Commit(ctx, key, id, stored); err != nil {
				c.finish(key, wait)
				return SubmitResult{}, err
			}
		}
		c.mu.Lock()
		if err := ctx.Err(); c.journal == nil && err != nil {
			// Canceled before the commit point: release the key without writing.
			delete(c.inflight, key)
			close(wait)
			c.mu.Unlock()
			return SubmitResult{}, err
		}
		// No other request can commit this key while we own inflight[key].
		c.tasks[id] = Task{TaskID: id, Status: statusPending, Payload: stored}
		c.bindings[key] = binding{taskID: id, payload: value}
		delete(c.inflight, key)
		close(wait)
		c.mu.Unlock()
		return SubmitResult{TaskID: id, Created: true}, nil
	}
}

// finish releases an inflight reservation without committing anything.
func (c *coordinator) finish(key string, wait chan struct{}) {
	c.mu.Lock()
	if c.inflight[key] == wait {
		delete(c.inflight, key)
	}
	close(wait)
	c.mu.Unlock()
}

// newTaskID returns a fresh opaque task ID: 32 lowercase hex characters from 16
// crypto/rand bytes. It never derives the ID from the idempotency key.
func (c *coordinator) newTaskID() (string, error) {
	for {
		var raw [taskIDBytes]byte
		if _, err := rand.Read(raw[:]); err != nil {
			return "", err
		}
		id := hex.EncodeToString(raw[:])
		c.mu.Lock()
		_, exists := c.tasks[id]
		c.mu.Unlock()
		if !exists {
			return id, nil
		}
	}
}

// Get returns the task for taskID without side effects. Unknown or malformed IDs
// return ErrTaskNotFound; a context done before the lookup returns ctx.Err().
func (c *coordinator) Get(ctx context.Context, taskID string) (Task, error) {
	if err := ctx.Err(); err != nil {
		return Task{}, err
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return Task{}, err
	}
	task, ok := c.tasks[taskID]
	if !ok {
		return Task{}, ErrTaskNotFound
	}
	// Return a copy so callers cannot mutate stored state through the slice.
	task.Payload = append(json.RawMessage(nil), task.Payload...)
	return task, nil
}

// decodeJSONValue parses raw as exactly one JSON value. Numbers are kept as
// json.Number so their literal text is preserved (1 and 1.0 are not equal), and
// objects decode to map[string]any so key order and whitespace do not matter.
func decodeJSONValue(raw json.RawMessage) (any, error) {
	if len(bytes.TrimSpace(raw)) == 0 {
		return nil, ErrInvalidRequest
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.UseNumber()
	var value any
	if err := dec.Decode(&value); err != nil {
		return nil, ErrInvalidRequest
	}
	if err := ensureEOF(dec); err != nil {
		return nil, err
	}
	return value, nil
}

// ensureEOF reports whether dec has no further JSON value after the first one.
func ensureEOF(dec *json.Decoder) error {
	var extra any
	err := dec.Decode(&extra)
	if errors.Is(err, io.EOF) {
		return nil
	}
	if err == nil {
		return fmt.Errorf("%w: trailing data", ErrInvalidRequest)
	}
	return fmt.Errorf("%w: %v", ErrInvalidRequest, err)
}
