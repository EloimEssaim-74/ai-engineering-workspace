package scheduler

import (
	"bytes"
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"reflect"
	"sort"
	"sync"
	"time"
)

const Lease = 10 * time.Second
const HardLimit = 60 * time.Second
const Suspect = 6 * time.Second
const SessionTTL = 90 * time.Second

type Fault string

func (f Fault) Error() string { return string(f) }

const (
	StaleEpoch        Fault = "STALE_EPOCH"
	InvalidSession    Fault = "INVALID_SESSION"
	NotFound          Fault = "TASK_NOT_FOUND"
	Stale             Fault = "STALE_ASSIGNMENT"
	Expired           Fault = "LEASE_EXPIRED"
	Conflict          Fault = "RESULT_CONFLICT"
	BadSeq            Fault = "BAD_SEQUENCE"
	Busy              Fault = "WORKER_BUSY"
	Closed            Fault = "CLAIM_CLOSED"
	HeartbeatRequired Fault = "HEARTBEAT_REQUIRED"
	Internal          Fault = "INTERNAL"
	Invalid           Fault = "INVALID_REQUEST"
)

type Fence struct {
	TaskID    string `json:"task_id"`
	Epoch     uint64 `json:"epoch,string"`
	Attempt   uint64 `json:"attempt,string"`
	SessionID string `json:"session_id"`
}
type Event struct {
	Fence
	Kind     string `json:"kind"`
	ClaimSeq uint64 `json:"claim_seq,string"`
	RenewSeq uint64 `json:"renew_seq,string"`
	// Nanoseconds since grant; replay verifies relative deadlines, never reuses clock.
	At     int64  `json:"at_ns"`
	Until  int64  `json:"until_ns"`
	Result []byte `json:"result,omitempty"`
}
type View struct {
	TaskID       string          `json:"task_id"`
	State        string          `json:"state"`
	Attempt      uint64          `json:"attempt,string"`
	Result       json.RawMessage `json:"result,omitempty"`
	WinningEpoch uint64          `json:"winning_epoch,string,omitempty"`
}
type Grant struct {
	Fence
	Payload   json.RawMessage `json:"payload"`
	Remaining int64           `json:"remaining_ms"`
	RenewNext uint64          `json:"renew_seq_next,string"`
}
type Registration struct {
	Epoch     uint64 `json:"epoch,string"`
	SessionID string `json:"session_id"`
	Token     string `json:"token"`
	Heartbeat int    `json:"heartbeat_ms"`
	Lease     int    `json:"lease_ms"`
}
type task struct {
	view    View
	payload json.RawMessage
	fence   Fence
	start   time.Time
	until   int64
	renew   uint64
	claim   uint64
	lastAt  int64
}
type session struct {
	reg  Registration
	seen time.Time
	seq  uint64
	last Fence
	busy string
}
type Coordinator struct {
	mu        sync.Mutex
	epoch     uint64
	now       func() time.Time
	append    func(string, Event) error
	tasks     map[string]*task
	queue     []string
	sessions  map[string]*session
	instances map[string]string
	failed    bool
}

func New(epoch uint64, now func() time.Time, appendEvent func(string, Event) error) *Coordinator {
	return &Coordinator{epoch: epoch, now: now, append: appendEvent, tasks: map[string]*task{}, sessions: map[string]*session{}, instances: map[string]string{}}
}
func (c *Coordinator) Add(id string, payload json.RawMessage) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.tasks[id] == nil {
		c.tasks[id] = &task{view: View{TaskID: id, State: "pending"}, payload: bytes.Clone(payload)}
		c.queue = append(c.queue, id)
	}
}
func (c *Coordinator) Replay(id string, e Event) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	t := c.tasks[id]
	if t == nil || e.TaskID != id || e.Epoch == 0 || e.Epoch >= c.epoch {
		return fmt.Errorf("invalid replay identity/epoch")
	}
	return apply(t, e)
}
func apply(t *task, e Event) error {
	bad := fmt.Errorf("illegal %s transition for %s", e.Kind, t.view.TaskID)
	if e.TaskID != t.view.TaskID || e.SessionID == "" || e.Attempt == 0 {
		return bad
	}
	switch e.Kind {
	case "grant":
		if t.view.State != "pending" || t.view.Attempt == math.MaxUint64 || e.Attempt != t.view.Attempt+1 || e.Epoch < t.fence.Epoch || e.ClaimSeq == 0 || e.At != 0 || e.Until != int64(Lease) || e.RenewSeq != 0 || len(e.Result) != 0 {
			return bad
		}
		t.view.State = "running"
		t.view.Attempt = e.Attempt
		t.fence = e.Fence
		t.until = e.Until
		t.renew = 0
		t.claim = e.ClaimSeq
		t.lastAt = 0
	case "renew":
		if t.view.State != "running" || e.Fence != t.fence || e.ClaimSeq != t.claim || e.RenewSeq != t.renew+1 || e.At < t.lastAt || e.At >= t.until || e.Until != min(e.At+int64(Lease), int64(HardLimit)) || e.Until < t.until || len(e.Result) != 0 {
			return bad
		}
		t.until = e.Until
		t.renew = e.RenewSeq
		t.lastAt = e.At
	case "expire", "recover":
		if t.view.State != "running" || e.Fence != t.fence || e.ClaimSeq != t.claim || e.RenewSeq != t.renew || e.Until != t.until || len(e.Result) != 0 || (e.Kind == "expire" && e.At < t.until) || (e.Kind == "recover" && e.At != 0) {
			return bad
		}
		t.view.State = "pending"
	case "complete":
		if t.view.State != "running" || e.Fence != t.fence || e.ClaimSeq != t.claim || e.RenewSeq != t.renew || e.Until != t.until || e.At < t.lastAt || e.At >= t.until || !json.Valid(e.Result) || len(e.Result) > 1<<20 {
			return bad
		}
		t.view.State = "completed"
		t.view.Result = bytes.Clone(e.Result)
		t.view.WinningEpoch = e.Epoch
	default:
		return bad
	}
	return nil
}
func (c *Coordinator) commit(t *task, e Event) error {
	if c.failed {
		return Internal
	}
	next := *t
	if err := apply(&next, e); err != nil {
		c.failed = true
		return Internal
	}
	if c.append != nil {
		if err := c.append(e.TaskID, e); err != nil {
			c.failed = true
			return Internal
		}
	}
	*t = next
	return nil
}
func (c *Coordinator) Recover() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.queue = nil
	ids := make([]string, 0, len(c.tasks))
	for id := range c.tasks {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, id := range ids {
		t := c.tasks[id]
		if t.view.State == "running" {
			if err := c.commit(t, event(t, "recover", 0)); err != nil {
				return err
			}
		}
		if t.view.State == "pending" {
			c.queue = append(c.queue, id)
		}
	}
	return nil
}
func event(t *task, kind string, at int64) Event {
	return Event{Fence: t.fence, Kind: kind, At: at, Until: t.until, RenewSeq: t.renew, ClaimSeq: t.claim}
}
func (c *Coordinator) expire(t *task, now time.Time) error {
	if t.view.State != "running" || now.Sub(t.start) < time.Duration(t.until) {
		return nil
	}
	if err := c.commit(t, event(t, "expire", int64(now.Sub(t.start)))); err != nil {
		return err
	}
	c.free(t)
	c.queue = append(c.queue, t.view.TaskID)
	return nil
}
func (c *Coordinator) free(t *task) {
	if s := c.sessions[t.fence.SessionID]; s != nil && s.busy == t.view.TaskID {
		s.busy = ""
	}
}
func (c *Coordinator) sweep(now time.Time) error {
	if c.failed {
		return Internal
	}
	for _, t := range c.tasks {
		if err := c.expire(t, now); err != nil {
			return err
		}
	}
	for id, s := range c.sessions {
		if now.Sub(s.seen) >= SessionTTL && s.busy == "" {
			delete(c.sessions, id)
		}
	}
	return nil
}
func (c *Coordinator) Scan() error { c.mu.Lock(); defer c.mu.Unlock(); return c.sweep(c.now()) }
func random(n int) string {
	b := make([]byte, n)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b)
}
func (c *Coordinator) Register(instance string) (Registration, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.failed {
		return Registration{}, Internal
	}
	now := c.now()
	if id, ok := c.instances[instance]; ok {
		if s := c.sessions[id]; s != nil && now.Sub(s.seen) < SessionTTL {
			s.seen = now
			return s.reg, nil
		}
		return Registration{}, InvalidSession
	}
	r := Registration{c.epoch, random(16), random(32), 2000, 10000}
	c.sessions[r.SessionID] = &session{reg: r, seen: now}
	c.instances[instance] = r.SessionID
	return r, nil
}
func (c *Coordinator) auth(e uint64, id, token string, now time.Time) (*session, error) {
	if e != c.epoch {
		return nil, StaleEpoch
	}
	s := c.sessions[id]
	if s == nil || subtle.ConstantTimeCompare([]byte(s.reg.Token), []byte(token)) != 1 || now.Sub(s.seen) >= SessionTTL {
		return nil, InvalidSession
	}
	if c.failed {
		return nil, Internal
	}
	return s, nil
}
func (c *Coordinator) Heartbeat(e uint64, id, token string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	now := c.now()
	s, err := c.auth(e, id, token, now)
	if err == nil {
		s.seen = now
	}
	return err
}
func (c *Coordinator) grant(t *task) *Grant {
	return &Grant{Fence: t.fence, Payload: bytes.Clone(t.payload), Remaining: max(0, (time.Duration(t.until) - c.now().Sub(t.start)).Milliseconds()), RenewNext: t.renew + 1}
}
func (c *Coordinator) Claim(e uint64, id, token string, seq uint64) (*Grant, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	now := c.now()
	s, err := c.auth(e, id, token, now)
	if err != nil {
		return nil, err
	}
	if err = c.sweep(now); err != nil {
		return nil, err
	}
	if seq == 0 {
		return nil, BadSeq
	}
	if seq == s.seq {
		if s.last.TaskID == "" {
			return nil, nil
		}
		t := c.tasks[s.last.TaskID]
		if t.view.State != "running" || t.fence != s.last {
			return nil, Closed
		}
		return c.grant(t), nil
	}
	if seq != s.seq+1 {
		return nil, BadSeq
	}
	if s.busy != "" {
		return nil, Busy
	}
	if now.Sub(s.seen) >= Suspect {
		return nil, HeartbeatRequired
	}
	if len(c.queue) == 0 {
		s.seq = seq
		s.last = Fence{}
		s.seen = now
		return nil, nil
	}
	// Prefer an assignment not previously held by this worker if available.
	idx := 0
	for i, tid := range c.queue {
		if c.tasks[tid].fence.SessionID != id {
			idx = i
			break
		}
	}
	t := c.tasks[c.queue[idx]]
	if t.view.Attempt == math.MaxUint64 {
		c.failed = true
		return nil, Internal
	}
	ev := Event{Fence: Fence{t.view.TaskID, c.epoch, t.view.Attempt + 1, id}, Kind: "grant", Until: int64(Lease), ClaimSeq: seq}
	if err = c.commit(t, ev); err != nil {
		return nil, err
	}
	t.start = now
	c.queue = append(c.queue[:idx], c.queue[idx+1:]...)
	s.busy = t.view.TaskID
	s.seq = seq
	s.last = t.fence
	s.seen = now
	return c.grant(t), nil
}
func (c *Coordinator) bound(f Fence, token string, now time.Time) (*task, *session, error) {
	s, err := c.auth(f.Epoch, f.SessionID, token, now)
	if err != nil {
		return nil, nil, err
	}
	t := c.tasks[f.TaskID]
	if t == nil {
		return nil, nil, NotFound
	}
	if t.fence != f || t.view.State == "pending" {
		return nil, nil, Stale
	}
	if t.view.State == "running" && now.Sub(t.start) >= time.Duration(t.until) {
		if err = c.expire(t, now); err != nil {
			return nil, nil, err
		}
		return nil, nil, Expired
	}
	return t, s, nil
}
func (c *Coordinator) Renew(f Fence, token string, seq uint64) (*Grant, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	now := c.now()
	t, s, err := c.bound(f, token, now)
	if err != nil {
		return nil, err
	}
	if t.view.State != "running" {
		return nil, Stale
	}
	if seq == 0 {
		return nil, BadSeq
	}
	if seq == t.renew {
		return c.grant(t), nil
	}
	if seq != t.renew+1 {
		return nil, BadSeq
	}
	ev := event(t, "renew", int64(now.Sub(t.start)))
	ev.RenewSeq = seq
	ev.Until = min(ev.At+int64(Lease), int64(HardLimit))
	if err = c.commit(t, ev); err != nil {
		return nil, err
	}
	s.seen = now
	return c.grant(t), nil
}
func equal(a, b []byte) bool {
	decode := func(raw []byte) any {
		var v any
		d := json.NewDecoder(bytes.NewReader(raw))
		d.UseNumber()
		_ = d.Decode(&v)
		return v
	}
	return reflect.DeepEqual(decode(a), decode(b))
}
func (c *Coordinator) Complete(f Fence, token string, result json.RawMessage) (bool, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	now := c.now()
	if !json.Valid(result) || len(result) > 1<<20 {
		return false, Invalid
	}
	t, s, err := c.bound(f, token, now)
	if err != nil {
		return false, err
	}
	if t.view.State == "completed" {
		if equal(t.view.Result, result) {
			return true, nil
		}
		return false, Conflict
	}
	ev := event(t, "complete", int64(now.Sub(t.start)))
	ev.Result = result
	if err = c.commit(t, ev); err != nil {
		return false, err
	}
	c.free(t)
	s.seen = now
	return false, nil
}
func (c *Coordinator) Get(id string) (View, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.failed {
		return View{}, Internal
	}
	t := c.tasks[id]
	if t == nil {
		return View{}, NotFound
	}
	v := t.view
	v.Result = bytes.Clone(v.Result)
	return v, nil
}
