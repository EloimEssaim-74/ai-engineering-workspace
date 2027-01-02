package rpc

import (
	"context"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"

	"distributed-backend/internal/scheduler"
	"distributed-backend/internal/storage"
)

// Scheduling exposes the original v1 service and independent v2 projection.
type Scheduling struct {
	base            Service
	c               *scheduler.Coordinator
	register, query string
}

func OpenScheduling(root, register, query string) (*Scheduling, error) {
	if register == "" || query == "" || register == query {
		return nil, fmt.Errorf("distinct nonempty register/query tokens required")
	}
	st, err := storage.OpenSchedule(root)
	if err != nil {
		return nil, err
	}
	base, err := OpenService(st.TasksDir())
	if err != nil {
		return nil, err
	}
	if st.Epoch == ^uint64(0) {
		return nil, fmt.Errorf("epoch exhausted")
	}
	// Validate replay before incrementing epoch; only valid prior epochs are allowed.
	c := scheduler.New(st.Epoch+1, time.Now, func(id string, e scheduler.Event) error {
		b, err := json.Marshal(e)
		if err != nil {
			return err
		}
		return st.Append(id, b)
	})
	ids := map[string]bool{}
	_, err = storage.Open(st.TasksDir(), func(r storage.Record) error { ids[r.ID] = true; c.Add(r.ID, r.Payload); return nil })
	if err != nil {
		return nil, err
	}
	eventIDs, err := st.EventTaskIDs()
	if err != nil {
		return nil, err
	}
	for _, id := range eventIDs {
		if !ids[id] {
			return nil, fmt.Errorf("orphan task %s", id)
		}
		events, err := st.Events(id)
		if err != nil {
			return nil, err
		}
		for _, raw := range events {
			var e scheduler.Event
			if err = json.Unmarshal(raw, &e); err != nil {
				return nil, err
			}
			if err = c.Replay(id, e); err != nil {
				return nil, err
			}
		}
	}
	if _, err = st.AdvanceEpoch(); err != nil {
		return nil, err
	}
	if err = c.Recover(); err != nil {
		return nil, err
	}
	return &Scheduling{base: base, c: c, register: register, query: query}, nil
}
func (s *Scheduling) Submit(ctx context.Context, key string, payload json.RawMessage) (SubmitResult, error) {
	r, err := s.base.Submit(ctx, key, payload)
	if err != nil {
		return r, err
	}
	t, err := s.base.Get(context.Background(), r.TaskID)
	if err != nil {
		return SubmitResult{}, err
	}
	s.c.Add(t.TaskID, t.Payload)
	return r, nil
}
func (s *Scheduling) Get(ctx context.Context, id string) (Task, error) { return s.base.Get(ctx, id) }
func (s *Scheduling) Scan() error                                      { return s.c.Scan() }
func (s *Scheduling) Handler() http.Handler {
	v1 := NewHandler(s)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !strings.HasPrefix(r.URL.Path, "/v2/") {
			v1.ServeHTTP(w, r)
			return
		}
		s.v2(w, r)
	})
}
func secret(a, b string) bool { return subtle.ConstantTimeCompare([]byte(a), []byte(b)) == 1 }
func bearer(r *http.Request) string {
	v := r.Header.Get("Authorization")
	if !strings.HasPrefix(v, "Bearer ") {
		return ""
	}
	return strings.TrimPrefix(v, "Bearer ")
}
func protocolError(w http.ResponseWriter, err error) {
	var f scheduler.Fault
	if !errors.As(err, &f) {
		f = scheduler.Internal
	}
	status := 409
	switch f {
	case scheduler.Invalid:
		status = 400
	case scheduler.NotFound:
		status = 404
	case scheduler.Internal:
		status = 500
	case scheduler.InvalidSession:
		status = 401
	}
	writeError(w, status, string(f), string(f))
}

type request struct {
	Instance  string          `json:"instance_id"`
	Epoch     uint64          `json:"epoch,string"`
	SessionID string          `json:"session_id"`
	TaskID    string          `json:"task_id"`
	Attempt   uint64          `json:"attempt,string"`
	ClaimSeq  uint64          `json:"claim_seq,string"`
	RenewSeq  uint64          `json:"renew_seq,string"`
	Result    json.RawMessage `json:"result"`
}

func strictRequest(w http.ResponseWriter, r *http.Request, fields string) (request, error) {
	var req request
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 2<<20))
	var obj map[string]json.RawMessage
	if err := dec.Decode(&obj); err != nil {
		return req, err
	}
	if err := ensureEOF(dec); err != nil {
		return req, err
	}
	keys := strings.Fields(fields)
	if len(obj) != len(keys) {
		return req, scheduler.Invalid
	}
	for _, k := range keys {
		v, ok := obj[k]
		if !ok || (k != "result" && string(v) == "null") {
			return req, scheduler.Invalid
		}
	}
	raw, _ := json.Marshal(obj)
	if err := json.Unmarshal(raw, &req); err != nil {
		return req, err
	}
	for _, k := range keys {
		switch k {
		case "epoch":
			if req.Epoch == 0 || string(obj[k]) != fmt.Sprintf("%q", fmt.Sprint(req.Epoch)) {
				return req, scheduler.Invalid
			}
		case "attempt":
			if req.Attempt == 0 || string(obj[k]) != fmt.Sprintf("%q", fmt.Sprint(req.Attempt)) {
				return req, scheduler.Invalid
			}
		case "claim_seq":
			if req.ClaimSeq == 0 || string(obj[k]) != fmt.Sprintf("%q", fmt.Sprint(req.ClaimSeq)) {
				return req, scheduler.Invalid
			}
		case "renew_seq":
			if req.RenewSeq == 0 || string(obj[k]) != fmt.Sprintf("%q", fmt.Sprint(req.RenewSeq)) {
				return req, scheduler.Invalid
			}
		case "task_id":
			if req.TaskID == "" {
				return req, scheduler.Invalid
			}
		case "session_id":
			if req.SessionID == "" {
				return req, scheduler.Invalid
			}
		}
	}
	return req, nil
}
func (s *Scheduling) v2(w http.ResponseWriter, r *http.Request) {
	path := r.URL.Path
	token := bearer(r)
	if strings.HasPrefix(path, "/v2/tasks/") {
		if r.Method != "GET" {
			w.Header().Set("Allow", "GET")
			writeError(w, 405, "METHOD_NOT_ALLOWED", "GET required")
			return
		}
		if !secret(token, s.query) {
			protocolError(w, scheduler.InvalidSession)
			return
		}
		v, err := s.c.Get(strings.TrimPrefix(path, "/v2/tasks/"))
		if err != nil {
			protocolError(w, err)
			return
		}
		writeJSON(w, 200, v)
		return
	}
	fields := "epoch session_id"
	switch path {
	case "/v2/workers/register":
		fields = "instance_id"
	case "/v2/workers/heartbeat":
	case "/v2/claims":
		fields += " claim_seq"
	case "/v2/leases/renew":
		fields += " task_id attempt renew_seq"
	case "/v2/completions":
		fields += " task_id attempt result"
	default:
		writeError(w, 404, "NOT_FOUND", "not found")
		return
	}
	if r.Method != "POST" {
		w.Header().Set("Allow", "POST")
		writeError(w, 405, "METHOD_NOT_ALLOWED", "POST required")
		return
	}
	req, err := strictRequest(w, r, fields)
	if err != nil {
		protocolError(w, scheduler.Invalid)
		return
	}
	f := scheduler.Fence{TaskID: req.TaskID, Epoch: req.Epoch, Attempt: req.Attempt, SessionID: req.SessionID}
	switch path {
	case "/v2/workers/register":
		if !secret(token, s.register) {
			protocolError(w, scheduler.InvalidSession)
			return
		}
		raw, err := hex.DecodeString(req.Instance)
		if err != nil || len(raw) != 16 || hex.EncodeToString(raw) != req.Instance {
			protocolError(w, scheduler.Invalid)
			return
		}
		reg, err := s.c.Register(req.Instance)
		if err != nil {
			protocolError(w, err)
			return
		}
		writeJSON(w, 200, reg)
	case "/v2/workers/heartbeat":
		if err = s.c.Heartbeat(req.Epoch, req.SessionID, token); err != nil {
			protocolError(w, err)
			return
		}
		writeJSON(w, 200, map[string]bool{"ok": true})
	case "/v2/claims":
		g, err := s.c.Claim(req.Epoch, req.SessionID, token, req.ClaimSeq)
		if err != nil {
			protocolError(w, err)
			return
		}
		if g == nil {
			w.WriteHeader(204)
			return
		}
		writeJSON(w, 200, g)
	case "/v2/leases/renew":
		g, err := s.c.Renew(f, token, req.RenewSeq)
		if err != nil {
			protocolError(w, err)
			return
		}
		writeJSON(w, 200, map[string]any{"remaining_ms": g.Remaining, "renew_seq_next": fmt.Sprint(g.RenewNext)})
	case "/v2/completions":
		if len(req.Result) > 1<<20 {
			writeError(w, 413, "RESULT_TOO_LARGE", "result exceeds 1 MiB")
			return
		}
		replay, err := s.c.Complete(f, token, req.Result)
		if err != nil {
			protocolError(w, err)
			return
		}
		writeJSON(w, 200, map[string]bool{"accepted": true, "replayed": replay})
	}
}
