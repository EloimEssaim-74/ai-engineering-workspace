package main

import (
	"context"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"strings"
	"testing"
	"time"
)

type submitBody struct {
	TaskID  string `json:"task_id"`
	Created bool   `json:"created"`
}

func httpGet(t *testing.T, url string) (int, []byte) {
	t.Helper()
	resp, err := http.Get(url)
	if err != nil {
		t.Fatalf("GET %s: %v", url, err)
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("GET %s read body: %v", url, err)
	}
	return resp.StatusCode, body
}

func httpPost(t *testing.T, url, body string) (int, []byte) {
	t.Helper()
	resp, err := http.Post(url, "application/json", strings.NewReader(body))
	if err != nil {
		t.Fatalf("POST %s: %v", url, err)
	}
	defer resp.Body.Close()
	out, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("POST %s read body: %v", url, err)
	}
	return resp.StatusCode, out
}

func waitListening(t *testing.T, baseURL string) {
	t.Helper()
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		resp, err := http.Get(baseURL + "/v1/tasks/not-ready")
		if err == nil {
			io.Copy(io.Discard, resp.Body)
			resp.Body.Close()
			return
		}
		time.Sleep(5 * time.Millisecond)
	}
	t.Fatalf("server at %s did not start within 3s", baseURL)
}

func TestServeBindFailureAndPortRelease(t *testing.T) {
	// Reserve a free loopback port, then release it for the first instance.
	probe, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("reserve free port: %v", err)
	}
	addr := probe.Addr().String()
	if err := probe.Close(); err != nil {
		t.Fatalf("release probe port: %v", err)
	}

	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- serve(ctx, addr, io.Discard) }()
	baseURL := "http://" + addr
	waitListening(t, baseURL)

	// End-to-end submit through the real listener.
	status, body := httpPost(t, baseURL+"/v1/tasks", `{"idempotency_key":"proc-key","payload":{"n":1}}`)
	if status != http.StatusOK {
		t.Fatalf("submit status = %d, want 200; body=%s", status, body)
	}
	var first submitBody
	if err := json.Unmarshal(body, &first); err != nil || first.TaskID == "" || !first.Created {
		t.Fatalf("submit response = %s, unmarshal err=%v", body, err)
	}
	status, body = httpPost(t, baseURL+"/v1/tasks", `{"idempotency_key":"proc-key","payload":{"n":1}}`)
	var again submitBody
	if err := json.Unmarshal(body, &again); err != nil || status != http.StatusOK || again.TaskID != first.TaskID || again.Created {
		t.Fatalf("duplicate submit status=%d body=%s, want 200 with same ID and created=false", status, body)
	}

	// A second instance must fail to bind while the first keeps serving.
	secondCtx, secondCancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer secondCancel()
	secondErr := serve(secondCtx, addr, io.Discard)
	if secondErr == nil {
		t.Fatalf("second instance unexpectedly bound %s", addr)
	}
	status, body = httpGet(t, baseURL+"/v1/tasks/"+first.TaskID)
	if status != http.StatusOK || !strings.Contains(string(body), first.TaskID) {
		t.Fatalf("first instance after failed second bind: status=%d body=%s", status, body)
	}

	cancel()
	select {
	case err := <-done:
		if err != nil {
			t.Fatalf("first instance shutdown: %v", err)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("first instance did not stop within 5s")
	}

	rebound, err := net.Listen("tcp", addr)
	if err != nil {
		t.Fatalf("port %s was not released after shutdown: %v", addr, err)
	}
	if err := rebound.Close(); err != nil {
		t.Fatalf("close rebound listener: %v", err)
	}
}

func TestServeInvalidAddress(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	if err := serve(ctx, "127.0.0.1:not-a-port", io.Discard); err == nil {
		t.Fatal("serve with invalid address returned nil error")
	}
}
