package scheduler

import (
	"encoding/json"
	"errors"
	"sync"
	"testing"
	"time"
)

type fixture struct {
	t      *testing.T
	c      *Coordinator
	now    time.Time
	a, b   Registration
	events []Event
}

func setup(t *testing.T) *fixture {
	x := &fixture{t: t, now: time.Unix(0, 0)}
	x.c = New(7, func() time.Time { return x.now }, func(_ string, e Event) error { x.events = append(x.events, e); return nil })
	x.c.Add("task", json.RawMessage("42"))
	x.a, _ = x.c.Register("a")
	x.b, _ = x.c.Register("b")
	return x
}
func (x *fixture) heartbeat(r Registration) {
	x.t.Helper()
	if err := x.c.Heartbeat(r.Epoch, r.SessionID, r.Token); err != nil {
		x.t.Fatal(err)
	}
}
func (x *fixture) claim(r Registration, seq uint64) *Grant {
	x.t.Helper()
	x.heartbeat(r)
	g, err := x.c.Claim(r.Epoch, r.SessionID, r.Token, seq)
	if err != nil || g == nil {
		x.t.Fatal(g, err)
	}
	return g
}
func (x *fixture) advance(d time.Duration) { x.now = x.now.Add(d) }
func wantErr(t *testing.T, err error, want Fault) {
	t.Helper()
	if !errors.Is(err, want) {
		t.Fatalf("got %v want %v", err, want)
	}
}
func TestF01F02F05ExpiryAndLate(t *testing.T) {
	x := setup(t)
	a := x.claim(x.a, 1)
	x.advance(Lease - time.Millisecond)
	x.heartbeat(x.b)
	if g, err := x.c.Claim(7, x.b.SessionID, x.b.Token, 1); err != nil || g != nil {
		t.Fatal(g, err)
	}
	x.advance(time.Millisecond)
	b := x.claim(x.b, 2)
	if b.Attempt != 2 {
		t.Fatal(b)
	}
	_, err := x.c.Complete(a.Fence, x.a.Token, []byte("1"))
	wantErr(t, err, Stale)
	if replay, err := x.c.Complete(b.Fence, x.b.Token, []byte("2")); err != nil || replay {
		t.Fatal(replay, err)
	}
	_, err = x.c.Complete(a.Fence, x.a.Token, []byte("3"))
	wantErr(t, err, Stale)
	v, _ := x.c.Get("task")
	if v.State != "completed" || string(v.Result) != "2" || len(x.events) != 4 {
		t.Fatal(v, x.events)
	}
}
func TestF03HardLimit(t *testing.T) {
	x := setup(t)
	g := x.claim(x.a, 1)
	for i := 1; i <= 19; i++ {
		x.advance(3 * time.Second)
		r, err := x.c.Renew(g.Fence, x.a.Token, uint64(i))
		if err != nil || r.Remaining > 10000 {
			t.Fatal(r, err)
		}
	}
	x.advance(2999 * time.Millisecond)
	x.heartbeat(x.b)
	if g, err := x.c.Claim(7, x.b.SessionID, x.b.Token, 1); err != nil || g != nil {
		t.Fatal(g, err)
	}
	x.advance(time.Millisecond)
	b := x.claim(x.b, 2)
	if b.Attempt != 2 {
		t.Fatal(b)
	}
}
func TestF08RenewBoundary(t *testing.T) {
	for _, offset := range []time.Duration{-time.Millisecond, 0, time.Millisecond} {
		for _, scanFirst := range []bool{false, true} {
			x := setup(t)
			a := x.claim(x.a, 1)
			x.advance(Lease + offset)
			if scanFirst {
				if err := x.c.Scan(); err != nil {
					t.Fatal(err)
				}
			}
			_, err := x.c.Renew(a.Fence, x.a.Token, 1)
			if offset < 0 {
				if err != nil {
					t.Fatal(err)
				}
				if err = x.c.Scan(); err != nil {
					t.Fatal(err)
				}
				v, _ := x.c.Get("task")
				if v.State != "running" {
					t.Fatal(v)
				}
			} else {
				if scanFirst {
					wantErr(t, err, Stale)
				} else {
					wantErr(t, err, Expired)
				}
				if err = x.c.Scan(); err != nil || len(x.events) != 2 {
					t.Fatal(err, x.events)
				}
			}
		}
	}
}
func TestF04AndF09ConcurrentResults(t *testing.T) {
	for _, oldFirst := range []bool{true, false} {
		x := setup(t)
		a := x.claim(x.a, 1)
		x.advance(Lease)
		b := x.claim(x.b, 1)
		if oldFirst {
			_, err := x.c.Complete(a.Fence, x.a.Token, []byte("0"))
			wantErr(t, err, Stale)
		}
		var wg sync.WaitGroup
		errs := make(chan error, 2)
		for _, r := range []string{"1", "2"} {
			wg.Add(1)
			go func(r string) { defer wg.Done(); _, err := x.c.Complete(b.Fence, x.b.Token, []byte(r)); errs <- err }(r)
		}
		wg.Wait()
		close(errs)
		success := 0
		for err := range errs {
			if err == nil {
				success++
			} else {
				wantErr(t, err, Conflict)
			}
		}
		if !oldFirst {
			_, err := x.c.Complete(a.Fence, x.a.Token, []byte("0"))
			wantErr(t, err, Stale)
		}
		if success != 1 || len(x.events) != 4 {
			t.Fatal(success, x.events)
		}
	}
}
func TestF07F12Replays(t *testing.T) {
	x := setup(t)
	a := x.claim(x.a, 1)
	g, err := x.c.Claim(7, x.a.SessionID, x.a.Token, 1)
	if err != nil || g.Fence != a.Fence {
		t.Fatal(g, err)
	}
	_, err = x.c.Claim(7, x.a.SessionID, x.a.Token, 3)
	wantErr(t, err, BadSeq)
	_, err = x.c.Claim(7, x.a.SessionID, x.a.Token, 2)
	wantErr(t, err, Busy)
	x.advance(3 * time.Second)
	r, err := x.c.Renew(a.Fence, x.a.Token, 1)
	if err != nil {
		t.Fatal(err)
	}
	x.advance(time.Second)
	r2, err := x.c.Renew(a.Fence, x.a.Token, 1)
	if err != nil || r2.Remaining >= r.Remaining || len(x.events) != 2 {
		t.Fatal(r2, err, x.events)
	}
	_, err = x.c.Renew(a.Fence, x.b.Token, 2)
	wantErr(t, err, InvalidSession)
	_, err = x.c.Renew(a.Fence, x.a.Token, 3)
	wantErr(t, err, BadSeq)
	if r, err := x.c.Complete(a.Fence, x.a.Token, []byte("{\"a\":1,\"b\":2}")); r || err != nil {
		t.Fatal(r, err)
	}
	for range 2 {
		if r, err := x.c.Complete(a.Fence, x.a.Token, []byte("{\"b\":2,\"a\":1}")); !r || err != nil {
			t.Fatal(r, err)
		}
	}
	_, err = x.c.Complete(a.Fence, x.a.Token, []byte("{\"a\":1.0,\"b\":2}"))
	wantErr(t, err, Conflict)
	if len(x.events) != 3 {
		t.Fatal(x.events)
	}
}
func TestF06F13ReplayValidation(t *testing.T) {
	x := setup(t)
	g := x.claim(x.a, 1)
	c := New(8, func() time.Time { return x.now }, nil)
	c.Add("task", []byte("42"))
	if err := c.Replay("task", x.events[0]); err != nil {
		t.Fatal(err)
	}
	if err := c.Replay("task", x.events[0]); err == nil {
		t.Fatal("duplicate grant accepted")
	}
	if err := c.Recover(); err != nil {
		t.Fatal(err)
	}
	_, err := c.Complete(g.Fence, x.a.Token, []byte("2"))
	wantErr(t, err, StaleEpoch)
	b, _ := c.Register("b")
	next, err := c.Claim(8, b.SessionID, b.Token, 1)
	if err != nil || next.Attempt != 2 {
		t.Fatal(next, err)
	}
}
func TestPublishFailureStopsScheduler(t *testing.T) {
	c := New(1, time.Now, func(string, Event) error { return errors.New("disk unavailable") })
	c.Add("task", []byte("1"))
	r, _ := c.Register("a")
	_, err := c.Claim(1, r.SessionID, r.Token, 1)
	wantErr(t, err, Internal)
	if c.tasks["task"].view.State != "pending" {
		t.Fatal("unpublished state exposed")
	}
	_, err = c.Get("task")
	wantErr(t, err, Internal)
}

func TestF04TwoWorkersAndF08ConcurrentScan(t *testing.T) {
	for range 20 {
		x := setup(t)
		a := x.claim(x.a, 1)
		x.advance(Lease)
		b := x.claim(x.b, 1)
		start := make(chan struct{})
		errorA := make(chan error, 1)
		errorB := make(chan error, 1)
		go func() { <-start; _, e := x.c.Complete(a.Fence, x.a.Token, []byte("1")); errorA <- e }()
		go func() { <-start; _, e := x.c.Complete(b.Fence, x.b.Token, []byte("2")); errorB <- e }()
		close(start)
		wantErr(t, <-errorA, Stale)
		if err := <-errorB; err != nil {
			t.Fatal(err)
		}
		v, _ := x.c.Get("task")
		if string(v.Result) != "2" || len(x.events) != 4 {
			t.Fatal(v, x.events)
		}
	}
	for _, offset := range []time.Duration{-time.Millisecond, 0, time.Millisecond} {
		x := setup(t)
		a := x.claim(x.a, 1)
		x.advance(Lease + offset)
		start := make(chan struct{})
		scan := make(chan error, 1)
		renew := make(chan error, 1)
		go func() { <-start; scan <- x.c.Scan() }()
		go func() { <-start; _, e := x.c.Renew(a.Fence, x.a.Token, 1); renew <- e }()
		close(start)
		if err := <-scan; err != nil {
			t.Fatal(err)
		}
		err := <-renew
		if offset < 0 {
			if err != nil {
				t.Fatal(err)
			}
		} else if err != Expired && err != Stale {
			t.Fatal(err)
		}
		if len(x.events) != 2 {
			t.Fatal(x.events)
		}
	}
}
