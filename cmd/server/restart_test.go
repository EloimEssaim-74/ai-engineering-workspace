package main

import (
	"bufio"
	"context"
	"encoding/json"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// Exercise the actual flag parsing and server wiring, not just OpenService.
func TestServerRestart(t *testing.T) {
	if dir := os.Getenv("P03_SERVER_CHILD_DIR"); dir != "" {
		os.Args = []string{"server", "-addr", "127.0.0.1:0", "-data", dir}
		main()
		return
	}
	dir := t.TempDir()
	var id string
	for attempt := 0; attempt < 2; attempt++ {
		func() {
			ctx, cancel := context.WithTimeout(t.Context(), 15*time.Second)
			defer cancel()
			cmd := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestServerRestart$")
			cmd.Env = append(os.Environ(), "P03_SERVER_CHILD_DIR="+dir)
			pipe, err := cmd.StderrPipe()
			if err != nil {
				t.Fatal(err)
			}
			if err := cmd.Start(); err != nil {
				t.Fatal(err)
			}
			defer func() {
				if err := cmd.Process.Kill(); err != nil {
					t.Error(err)
				}
				err := cmd.Wait()
				if err == nil || ctx.Err() != nil {
					t.Errorf("expected forced stop, got %v context %v", err, ctx.Err())
				}
				t.Logf("pid=%d forced stop: %v", cmd.Process.Pid, err)
			}()
			line, err := bufio.NewReader(pipe).ReadString('\n')
			if err != nil || !strings.HasPrefix(line, "listening on ") {
				t.Fatal(line, err)
			}
			url := "http://" + strings.TrimSpace(strings.TrimPrefix(line, "listening on ")) + "/v1/tasks"
			client := http.Client{Timeout: 5 * time.Second}
			resp, err := client.Post(url, "application/json", strings.NewReader(`{"idempotency_key":"confirmed","payload":42}`))
			if err != nil {
				t.Fatal(err)
			}
			defer resp.Body.Close()
			var got submitBody
			if err := json.NewDecoder(resp.Body).Decode(&got); err != nil {
				t.Fatal(err)
			}
			if attempt == 0 {
				id = got.TaskID
			}
			if resp.StatusCode != 200 || id == "" || got.TaskID != id || got.Created != (attempt == 0) {
				t.Fatal(resp.Status, got)
			}
			t.Logf("pid=%d HTTP %d id=%s created=%t", cmd.Process.Pid, resp.StatusCode, id, got.Created)
		}()
	}
	// A damaged record must prevent startup even if another task is intact.
	if err := os.WriteFile(filepath.Join(dir, "broken.task"), []byte("short"), 0600); err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(t.Context(), time.Second)
	defer cancel()
	var log strings.Builder
	if err := servePersistent(ctx, "127.0.0.1:0", &log, dir); err == nil || !strings.Contains(err.Error(), "truncated") || log.Len() != 0 {
		t.Fatalf("startup err=%v log=%s", err, log.String())
	}
}
