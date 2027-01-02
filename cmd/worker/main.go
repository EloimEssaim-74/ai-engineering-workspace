package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"reflect"
	"strconv"
	"strings"
	"syscall"
	"time"
)

type registration struct {
	Epoch       string `json:"epoch"`
	SessionID   string `json:"session_id"`
	Token       string `json:"token"`
	HeartbeatMS int64  `json:"heartbeat_ms"`
	LeaseMS     int64  `json:"lease_ms"`
}

type assignment struct {
	TaskID    string          `json:"task_id"`
	Epoch     string          `json:"epoch"`
	Attempt   string          `json:"attempt"`
	SessionID string          `json:"session_id"`
	Payload   json.RawMessage `json:"payload"`
	Remaining int64           `json:"remaining_ms"`
	RenewNext string          `json:"renew_seq_next"`
}

type renewal struct {
	Remaining int64  `json:"remaining_ms"`
	RenewNext string `json:"renew_seq_next"`
}

type receipt struct {
	Accepted bool `json:"accepted"`
	Replayed bool `json:"replayed"`
}

type taskView struct {
	State        string          `json:"state"`
	Attempt      string          `json:"attempt"`
	WinningEpoch string          `json:"winning_epoch"`
	Result       json.RawMessage `json:"result"`
}

type apiError struct {
	Status int
	Code   string
}

func (e *apiError) Error() string { return fmt.Sprintf("HTTP %d %s", e.Status, e.Code) }

func sessionLost(err error) bool {
	var e *apiError
	return errors.As(err, &e) && (e.Code == "STALE_EPOCH" || e.Code == "INVALID_SESSION")
}

func hasCode(err error, code string) bool {
	var e *apiError
	return errors.As(err, &e) && e.Code == code
}

func transient(err error) bool {
	if err == nil {
		return false
	}
	var e *apiError
	return !errors.As(err, &e) || e.Status == 500 || e.Status == 503
}

type worker struct {
	base          string
	registerToken string
	queryToken    string
	client        *http.Client
	logger        *log.Logger
	workDelay     time.Duration
	resultDelay   time.Duration
}

// validateEndpoint constrains the demonstration to the local HTTP protocol.
// The client refuses redirects, so bearer credentials never follow one.
func validateEndpoint(raw string) (string, error) {
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "http" || u.User != nil || u.Host == "" ||
		u.RawQuery != "" || u.Fragment != "" || (u.Path != "" && u.Path != "/") {
		return "", errors.New("addr must be an HTTP loopback base URL")
	}
	ip := net.ParseIP(u.Hostname())
	if u.Hostname() != "localhost" && (ip == nil || !ip.IsLoopback()) {
		return "", errors.New("addr must use localhost or a loopback IP")
	}
	return strings.TrimRight(raw, "/"), nil
}

func (w *worker) request(ctx context.Context, method, path, token string, body any, out any) (int, error) {
	var r io.Reader
	if body != nil {
		b, err := json.Marshal(body)
		if err != nil {
			return 0, err
		}
		r = bytes.NewReader(b)
	}
	req, err := http.NewRequestWithContext(ctx, method, w.base+path, r)
	if err != nil {
		return 0, err
	}
	req.Header.Set("Authorization", "Bearer "+token)
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := w.client.Do(req)
	if err != nil {
		return 0, err
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		var envelope struct {
			Error struct {
				Code string `json:"code"`
			} `json:"error"`
		}
		_ = json.NewDecoder(resp.Body).Decode(&envelope)
		return resp.StatusCode, &apiError{resp.StatusCode, envelope.Error.Code}
	}
	if out != nil && resp.StatusCode != http.StatusNoContent {
		if err := json.NewDecoder(resp.Body).Decode(out); err != nil {
			return resp.StatusCode, err
		}
	}
	return resp.StatusCode, nil
}

func wait(ctx context.Context, delay time.Duration) bool {
	if delay <= 0 {
		return ctx.Err() == nil
	}
	timer := time.NewTimer(delay)
	defer timer.Stop()
	select {
	case <-timer.C:
		return true
	case <-ctx.Done():
		return false
	}
}

func randomID() (string, error) {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", err
	}
	return hex.EncodeToString(b[:]), nil
}

func (w *worker) run(ctx context.Context) error {
	for ctx.Err() == nil {
		instance, err := randomID()
		if err != nil {
			return err
		}
		var reg registration
		backoff := 100 * time.Millisecond
		for ctx.Err() == nil {
			_, err = w.request(ctx, http.MethodPost, "/v2/workers/register", w.registerToken,
				map[string]string{"instance_id": instance}, &reg)
			if err == nil {
				break
			}
			if !transient(err) {
				return fmt.Errorf("register: %w", err)
			}
			if !wait(ctx, backoff) {
				return nil
			}
			backoff = min(backoff*2, time.Second)
		}
		if ctx.Err() != nil {
			break
		}
		if reg.Epoch == "" || reg.SessionID == "" || reg.Token == "" ||
			reg.HeartbeatMS <= 0 || reg.LeaseMS <= 0 {
			return errors.New("incomplete registration")
		}
		w.logger.Printf("registered epoch=%s", reg.Epoch)
		err = w.runSession(ctx, reg)
		if ctx.Err() != nil {
			break
		}
		if !sessionLost(err) {
			return err
		}
		w.logger.Print("session invalidated; registering a new instance")
	}
	return nil
}

func sessionBody(reg registration) map[string]string {
	return map[string]string{"epoch": reg.Epoch, "session_id": reg.SessionID}
}

func boundBody(reg registration, a assignment) map[string]string {
	return map[string]string{
		"epoch": reg.Epoch, "session_id": reg.SessionID,
		"task_id": a.TaskID, "attempt": a.Attempt,
	}
}

func (w *worker) heartbeat(ctx context.Context, reg registration) error {
	_, err := w.request(ctx, http.MethodPost, "/v2/workers/heartbeat", reg.Token, sessionBody(reg), nil)
	return err
}

func (w *worker) runSession(ctx context.Context, reg registration) error {
	seq := uint64(1)
	heartbeatEvery := time.Duration(reg.HeartbeatMS) * time.Millisecond
	nextHeartbeat := time.Now().Add(heartbeatEvery)
	backoff := 100 * time.Millisecond
	for ctx.Err() == nil {
		if time.Now().After(nextHeartbeat) {
			err := w.heartbeat(ctx, reg)
			if sessionLost(err) {
				return err
			}
			if err == nil {
				nextHeartbeat = time.Now().Add(heartbeatEvery)
			}
		}
		body := sessionBody(reg)
		body["claim_seq"] = strconv.FormatUint(seq, 10)
		var a assignment
		sent := time.Now()
		status, err := w.request(ctx, http.MethodPost, "/v2/claims", reg.Token, body, &a)
		if err != nil {
			if sessionLost(err) {
				return err
			}
			if hasCode(err, "HEARTBEAT_REQUIRED") {
				if hbErr := w.heartbeat(ctx, reg); sessionLost(hbErr) {
					return hbErr
				}
				if !wait(ctx, backoff) {
					break
				}
				continue
			}
			if hasCode(err, "CLAIM_CLOSED") {
				// This sequence had a grant that expired before its response was observed.
				seq++
				backoff = 100 * time.Millisecond
				continue
			}
			if transient(err) || hasCode(err, "WORKER_BUSY") {
				if !wait(ctx, backoff) {
					break
				}
				backoff = min(backoff*2, time.Second)
				continue
			}
			return fmt.Errorf("claim: %w", err)
		}
		backoff = 100 * time.Millisecond
		if seq == ^uint64(0) {
			return errors.New("claim sequence exhausted")
		}
		seq++
		if status == http.StatusNoContent {
			if !wait(ctx, 500*time.Millisecond) {
				break
			}
			continue
		}
		if a.TaskID == "" || a.Epoch != reg.Epoch || a.SessionID != reg.SessionID ||
			a.Attempt == "" || a.RenewNext == "" || len(a.Payload) == 0 {
			return errors.New("invalid assignment response")
		}
		w.logger.Printf("claimed task=%s epoch=%s attempt=%s", a.TaskID, a.Epoch, a.Attempt)
		if err := w.execute(ctx, reg, a, sent); sessionLost(err) {
			return err
		} else if err != nil && ctx.Err() == nil {
			w.logger.Printf("abandoned task=%s epoch=%s attempt=%s: %v", a.TaskID, a.Epoch, a.Attempt, err)
		}
		nextHeartbeat = time.Now().Add(heartbeatEvery)
	}
	return nil
}

func leaseDeadline(sent time.Time, remaining int64) time.Time {
	return sent.Add(time.Duration(remaining) * time.Millisecond)
}

func (w *worker) execute(ctx context.Context, reg registration, a assignment, sent time.Time) error {
	deadline := leaseDeadline(sent, a.Remaining)
	if !time.Now().Before(deadline) {
		return errors.New("assignment has no confirmed lease time")
	}
	w.logger.Printf("executing task=%s epoch=%s attempt=%s", a.TaskID, a.Epoch, a.Attempt)

	// The demonstration is a pure computation (echo the original JSON).
	// Delay flags simulate bounded work and result transmission without modifying external state.
	workUntil := time.Now().Add(w.workDelay)
	var result json.RawMessage
	var resultUntil time.Time
	nextRenew := time.Now().Add(3 * time.Second)
	nextHeartbeat := time.Now().Add(time.Duration(reg.HeartbeatMS) * time.Millisecond)
	for ctx.Err() == nil {
		now := time.Now()
		if !now.Before(deadline) {
			return errors.New("local lease expired")
		}
		if result == nil && !now.Before(workUntil) {
			result = append(json.RawMessage(nil), a.Payload...)
			resultUntil = now.Add(w.resultDelay)
			w.logger.Printf("executed task=%s epoch=%s attempt=%s", a.TaskID, a.Epoch, a.Attempt)
		}
		if result != nil && !now.Before(resultUntil) {
			return w.complete(ctx, reg, a, result, deadline)
		}
		if !now.Before(nextRenew) {
			body := boundBody(reg, a)
			body["renew_seq"] = a.RenewNext
			renewCtx, cancel := context.WithDeadline(ctx, deadline)
			var renewed renewal
			sendTime := time.Now()
			_, err := w.request(renewCtx, http.MethodPost, "/v2/leases/renew", reg.Token, body, &renewed)
			cancel()
			if err == nil {
				deadline = leaseDeadline(sendTime, renewed.Remaining)
				if renewed.RenewNext == "" {
					return errors.New("incomplete renewal")
				}
				a.RenewNext = renewed.RenewNext
				nextRenew = time.Now().Add(3 * time.Second)
			} else if transient(err) {
				// Preserve the old confirmed deadline and request sequence.
				// No work or completion occurs until the renewal is resolved.
				if err := w.retryRenew(ctx, reg, &a, body, &deadline); err != nil {
					return err
				}
				nextRenew = time.Now().Add(3 * time.Second)
			} else {
				return err
			}
			continue
		}
		if !now.Before(nextHeartbeat) {
			hbCtx, cancel := context.WithDeadline(ctx, deadline)
			err := w.heartbeat(hbCtx, reg)
			cancel()
			if sessionLost(err) {
				return err
			}
			nextHeartbeat = time.Now().Add(time.Duration(reg.HeartbeatMS) * time.Millisecond)
			continue
		}
		wake := nextRenew
		for _, candidate := range []time.Time{nextHeartbeat, deadline} {
			if candidate.Before(wake) {
				wake = candidate
			}
		}
		if result == nil && workUntil.Before(wake) {
			wake = workUntil
		} else if result != nil && resultUntil.Before(wake) {
			wake = resultUntil
		}
		if !wait(ctx, time.Until(wake)) {
			break
		}
	}
	return ctx.Err()
}

func (w *worker) retryRenew(ctx context.Context, reg registration, a *assignment, body map[string]string, deadline *time.Time) error {
	retryCtx, cancel := context.WithDeadline(ctx, *deadline)
	defer cancel()
	for backoff := 100 * time.Millisecond; wait(retryCtx, backoff); backoff = min(backoff*2, time.Second) {
		sent := time.Now()
		var r renewal
		_, err := w.request(retryCtx, http.MethodPost, "/v2/leases/renew", reg.Token, body, &r)
		if err != nil {
			if !transient(err) {
				return err
			}
			continue
		}
		if r.RenewNext == "" {
			return errors.New("incomplete renewal")
		}
		*deadline = leaseDeadline(sent, r.Remaining)
		a.RenewNext = r.RenewNext
		return nil
	}
	return errors.New("unable to confirm renewal before local expiry")
}

func equalJSON(left, right json.RawMessage) bool {
	decode := func(b []byte) (any, error) {
		d := json.NewDecoder(bytes.NewReader(b))
		d.UseNumber()
		var value any
		err := d.Decode(&value)
		return value, err
	}
	l, le := decode(left)
	r, re := decode(right)
	return le == nil && re == nil && reflect.DeepEqual(l, r)
}

func (w *worker) complete(ctx context.Context, reg registration, a assignment, result json.RawMessage, deadline time.Time) error {
	body := map[string]any{
		"epoch": reg.Epoch, "session_id": reg.SessionID, "task_id": a.TaskID,
		"attempt": a.Attempt, "result": result,
	}
	completionCtx, cancel := context.WithDeadline(ctx, deadline)
	defer cancel()
	for backoff := 100 * time.Millisecond; completionCtx.Err() == nil; backoff = min(backoff*2, time.Second) {
		var r receipt
		_, err := w.request(completionCtx, http.MethodPost, "/v2/completions", reg.Token, body, &r)
		if err == nil && r.Accepted {
			w.logger.Printf("completed task=%s epoch=%s attempt=%s replayed=%t", a.TaskID, a.Epoch, a.Attempt, r.Replayed)
			return nil
		}
		if err == nil {
			return errors.New("missing completion receipt")
		}
		if !transient(err) && !sessionLost(err) {
			return err
		}
		// A lost response could mean the result was already durable. Query before
		// retrying and never construct a different completion request.
		var view taskView
		_, readErr := w.request(completionCtx, http.MethodGet, "/v2/tasks/"+url.PathEscape(a.TaskID), w.queryToken, nil, &view)
		if readErr == nil && view.State == "completed" {
			if view.Attempt == a.Attempt && view.WinningEpoch == a.Epoch && equalJSON(view.Result, result) {
				w.logger.Printf("completed task=%s epoch=%s attempt=%s confirmed=query", a.TaskID, a.Epoch, a.Attempt)
				// Even when a query confirms the result, abandon an invalidated session.
				if sessionLost(err) {
					return err
				}
				return nil
			}
			return errors.New("task already completed by a different result or attempt")
		}
		if sessionLost(err) {
			return err
		}
		if !wait(completionCtx, backoff) {
			break
		}
	}
	return errors.New("completion not confirmed before local expiry")
}

func main() {
	addr := flag.String("addr", "http://127.0.0.1:8080", "loopback coordinator HTTP base URL")
	regToken := flag.String("register-token", os.Getenv("P03_REGISTER_TOKEN"), "registration bearer token (prefer P03_REGISTER_TOKEN)")
	queryToken := flag.String("query-token", os.Getenv("P03_QUERY_TOKEN"), "query bearer token (prefer P03_QUERY_TOKEN)")
	workDelay := flag.Duration("work-delay", 0, "simulated local computation delay")
	resultDelay := flag.Duration("result-delay", 0, "delay between computation and submission")
	flag.Parse()
	base, err := validateEndpoint(*addr)
	if err != nil || *regToken == "" || *queryToken == "" || *workDelay < 0 || *resultDelay < 0 {
		fmt.Fprintln(os.Stderr, "worker: valid loopback address, registration/query credentials and nonnegative durations required")
		os.Exit(2)
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	w := worker{
		base: base, registerToken: *regToken, queryToken: *queryToken,
		workDelay: *workDelay, resultDelay: *resultDelay,
		client: &http.Client{Timeout: 2 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }},
		logger: log.New(os.Stderr, "worker: ", log.LstdFlags),
	}
	if err := w.run(ctx); err != nil {
		fmt.Fprintln(os.Stderr, "worker:", err)
		os.Exit(1)
	}
}
