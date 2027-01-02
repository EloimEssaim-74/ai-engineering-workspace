package tests

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"distributed-backend/internal/rpc"
	"distributed-backend/internal/scheduler"
	"distributed-backend/internal/storage"
)

const registerKey = "test-register"
const queryKey = "test-query"

func fetch(t *testing.T, url, method, token, body string, want int) []byte {
	t.Helper()
	req, err := http.NewRequestWithContext(t.Context(), method, url, strings.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("Content-Type", "application/json")
	res, err := (&http.Client{Timeout: 5 * time.Second}).Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	var out bytes.Buffer
	_, err = out.ReadFrom(res.Body)
	if err != nil {
		t.Fatal(err)
	}
	if res.StatusCode != want {
		t.Fatalf("%s %s status=%d want=%d body=%s", method, url, res.StatusCode, want, out.String())
	}
	return out.Bytes()
}
func parse[T any](t *testing.T, b []byte) T {
	t.Helper()
	var v T
	if err := json.Unmarshal(b, &v); err != nil {
		t.Fatal(err)
	}
	return v
}
func submitTask(t *testing.T, url, key string) rpc.SubmitResult {
	return parse[rpc.SubmitResult](t, fetch(t, url+"/v1/tasks", "POST", "", fmt.Sprintf(`{"idempotency_key":%q,"payload":42}`, key), 200))
}
func register(t *testing.T, url string, n int) scheduler.Registration {
	return parse[scheduler.Registration](t, fetch(t, url+"/v2/workers/register", "POST", registerKey, fmt.Sprintf(`{"instance_id":"%032x"}`, n), 200))
}
func claimTask(t *testing.T, url string, r scheduler.Registration) *scheduler.Grant {
	return parse[*scheduler.Grant](t, fetch(t, url+"/v2/claims", "POST", r.Token, fmt.Sprintf(`{"epoch":"%d","session_id":%q,"claim_seq":"1"}`, r.Epoch, r.SessionID), 200))
}
func completeTask(t *testing.T, url string, r scheduler.Registration, g *scheduler.Grant, want int) []byte {
	return fetch(t, url+"/v2/completions", "POST", r.Token, fmt.Sprintf(`{"epoch":"%d","session_id":%q,"task_id":%q,"attempt":"%d","result":42}`, g.Epoch, g.SessionID, g.TaskID, g.Attempt), want)
}
func viewTask(t *testing.T, url, id string) scheduler.View {
	return parse[scheduler.View](t, fetch(t, url+"/v2/tasks/"+id, "GET", queryKey, "", 200))
}
func TestMigrationRPCRecovery(t *testing.T) {
	old := filepath.Join(t.TempDir(), "old")
	base, err := rpc.OpenService(old)
	if err != nil {
		t.Fatal(err)
	}
	first, err := base.Submit(t.Context(), "old", []byte("42"))
	if err != nil {
		t.Fatal(err)
	}
	root := filepath.Join(t.TempDir(), "new")
	if err = storage.Migrate(old, root); err != nil {
		t.Fatal(err)
	}
	open := func() *httptest.Server {
		s, err := rpc.OpenScheduling(root, registerKey, queryKey)
		if err != nil {
			t.Fatal(err)
		}
		srv := httptest.NewServer(s.Handler())
		t.Cleanup(srv.Close)
		return srv
	}
	s := open()
	r := register(t, s.URL, 1)
	same := submitTask(t, s.URL, "old")
	if same.Created || same.TaskID != first.TaskID {
		t.Fatal(same, first)
	}
	fetch(t, s.URL+"/v1/tasks", "POST", "", `{"idempotency_key":"old","payload":43}`, 409)
	g := claimTask(t, s.URL, r)
	if g.TaskID != first.TaskID {
		t.Fatal(g)
	}
	res := completeTask(t, s.URL, r, g, 200)
	if !bytes.Contains(res, []byte(`"replayed":false`)) {
		t.Fatal(string(res))
	}
	res = completeTask(t, s.URL, r, g, 200)
	if !bytes.Contains(res, []byte(`"replayed":true`)) {
		t.Fatal(string(res))
	}
	second := submitTask(t, s.URL, "pending")
	r2 := register(t, s.URL, 2)
	g2 := claimTask(t, s.URL, r2)
	if g2.TaskID != second.TaskID {
		t.Fatal(g2)
	}
	s.Close()
	s = open()
	res = completeTask(t, s.URL, r2, g2, 409)
	if !bytes.Contains(res, []byte("STALE_EPOCH")) {
		t.Fatal(string(res))
	}
	v := viewTask(t, s.URL, first.TaskID)
	if v.State != "completed" || string(v.Result) != "42" {
		t.Fatal(v)
	}
	v = viewTask(t, s.URL, second.TaskID)
	if v.State != "pending" || v.Attempt != 1 {
		t.Fatal(v)
	}
	r3 := register(t, s.URL, 3)
	g3 := claimTask(t, s.URL, r3)
	if g3.Attempt != 2 || g3.Epoch <= g2.Epoch {
		t.Fatal(g3)
	}
	completeTask(t, s.URL, r3, g3, 200)
	if v = viewTask(t, s.URL, second.TaskID); v.State != "completed" || v.Attempt != 2 {
		t.Fatal(v)
	}
	v1 := parse[rpc.Task](t, fetch(t, s.URL+"/v1/tasks/"+first.TaskID, "GET", "", "", 200))
	if v1.Status != "pending" {
		t.Fatal(v1)
	}
	fetch(t, s.URL+"/v2/tasks/"+first.TaskID, "GET", "wrong", "", 401)
	fetch(t, s.URL+"/v2/claims", "POST", r3.Token, fmt.Sprintf(`{"epoch":"%d","session_id":%q,"claim_seq":"01"}`, r3.Epoch, r3.SessionID), 400)
	t.Logf("migration id=%s; epoch %d -> %d; recovered attempt %d; completed preserved", first.TaskID, g2.Epoch, g3.Epoch, g3.Attempt)
}

type process struct {
	cmd     *exec.Cmd
	lines   chan string
	stopped bool
}

func launch(t *testing.T, bin string, args ...string) *process {
	t.Helper()
	cmd := exec.CommandContext(t.Context(), bin, args...)
	cmd.Env = append(os.Environ(), "P03_REGISTER_TOKEN="+registerKey, "P03_QUERY_TOKEN="+queryKey)
	stderr, err := cmd.StderrPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	p := &process{cmd: cmd, lines: make(chan string, 256)}
	go func() {
		defer close(p.lines)
		scan := bufio.NewScanner(stderr)
		for scan.Scan() {
			select {
			case p.lines <- scan.Text():
			case <-t.Context().Done():
				return
			}
		}
	}()
	t.Cleanup(func() {
		if !p.stopped {
			_ = cmd.Process.Kill()
			_ = cmd.Wait()
			p.stopped = true
		}
	})
	t.Logf("started pid=%d %s", cmd.Process.Pid, filepath.Base(bin))
	return p
}
func (p *process) until(t *testing.T, needle string, timeout time.Duration) string {
	t.Helper()
	timer := time.NewTimer(timeout)
	defer timer.Stop()
	for {
		select {
		case line, ok := <-p.lines:
			if !ok {
				t.Fatalf("pid %d exited before %s", p.cmd.Process.Pid, needle)
			}
			t.Logf("pid=%d %s", p.cmd.Process.Pid, line)
			if strings.Contains(line, needle) {
				return line
			}
		case <-timer.C:
			t.Fatalf("pid %d timeout waiting for %s", p.cmd.Process.Pid, needle)
		}
	}
}
func (p *process) kill(t *testing.T) {
	t.Helper()
	if err := p.cmd.Process.Kill(); err != nil {
		t.Fatal(err)
	}
	err := p.cmd.Wait()
	p.stopped = true
	if err == nil {
		t.Fatal("expected forced exit")
	}
	t.Logf("pid=%d killed: %v", p.cmd.Process.Pid, err)
}
func TestRealWorkersFailureAndRestart(t *testing.T) {
	if testing.Short() {
		t.Skip("real process integration")
	}
	dir := t.TempDir()
	root := filepath.Join(dir, "schedule")
	if err := storage.Migrate("", root); err != nil {
		t.Fatal(err)
	}
	build := func(name string) string {
		bin := filepath.Join(dir, name+".exe")
		cmd := exec.Command("go", "build", "-o", bin, "../cmd/"+name)
		if output, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("build %s: %v %s", name, err, output)
		}
		return bin
	}
	server, worker := build("server"), build("worker")
	startServer := func() (*process, string) {
		c := launch(t, server, "-addr", "127.0.0.1:0", "-schedule", root)
		line := c.until(t, "listening on ", 15*time.Second)
		return c, "http://" + strings.TrimSpace(strings.SplitN(line, "listening on ", 2)[1])
	}
	c, url := startServer()
	for i, barrier := range []string{"claimed task=", "executed task="} {
		r := submitTask(t, url, fmt.Sprintf("crash-%d", i))
		a := launch(t, worker, "-addr", url, "-work-delay", map[bool]string{true: "30s", false: "0s"}[i == 0], "-result-delay", "30s")
		a.until(t, barrier+r.TaskID, 10*time.Second)
		b := launch(t, worker, "-addr", url)
		a.kill(t)
		b.until(t, "completed task="+r.TaskID, 20*time.Second)
		v := viewTask(t, url, r.TaskID)
		if v.Attempt != 2 || v.State != "completed" || string(v.Result) != "42" {
			t.Fatal(v)
		}
		t.Logf("crash window %s recovered task=%s attempt=%d", barrier, r.TaskID, v.Attempt)
		b.kill(t)
	}
	r := submitTask(t, url, "restart")
	a := launch(t, worker, "-addr", url, "-work-delay", "30s")
	a.until(t, "claimed task="+r.TaskID, 10*time.Second)
	c.kill(t)
	a.kill(t)
	c, url = startServer()
	// Old completed results and pending running state recovered.
	for i := range 2 {
		old := submitTask(t, url, fmt.Sprintf("crash-%d", i))
		v := viewTask(t, url, old.TaskID)
		if old.Created || v.State != "completed" || v.Attempt != 2 {
			t.Fatal(old, v)
		}
	}
	v := viewTask(t, url, r.TaskID)
	if v.State != "pending" || v.Attempt != 1 {
		t.Fatal(v)
	}
	b := launch(t, worker, "-addr", url)
	b.until(t, "completed task="+r.TaskID, 10*time.Second)
	v = viewTask(t, url, r.TaskID)
	if v.State != "completed" || v.Attempt != 2 || v.WinningEpoch != 2 {
		t.Fatal(v)
	}
	b.kill(t)
	c.kill(t)
	st, err := storage.OpenSchedule(root)
	if err != nil {
		t.Fatal(err)
	}
	ev, err := st.Events(r.TaskID)
	if err != nil {
		t.Fatal(err)
	}
	kinds := []string{}
	for _, raw := range ev {
		kinds = append(kinds, parse[scheduler.Event](t, raw).Kind)
	}
	if strings.Join(kinds, ",") != "grant,recover,grant,complete" {
		t.Fatal(kinds)
	}
	t.Logf("coordinator restart recovered epoch=%d attempt=%d chain=%v", st.Epoch, v.Attempt, kinds)
}

func TestCompletionResponseLost(t *testing.T) {
	root := filepath.Join(t.TempDir(), "schedule")
	if err := storage.Migrate("", root); err != nil {
		t.Fatal(err)
	}
	s, err := rpc.OpenScheduling(root, registerKey, queryKey)
	if err != nil {
		t.Fatal(err)
	}
	handler := s.Handler()
	srv := httptest.NewServer(handler)
	defer srv.Close()
	r := submitTask(t, srv.URL, "lost")
	reg := register(t, srv.URL, 4)
	g := claimTask(t, srv.URL, reg)
	dropped := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, req)
		if rec.Code != 200 || !strings.Contains(rec.Body.String(), "\"replayed\":false") {
			t.Errorf("first completion: %d %s", rec.Code, rec.Body)
		}
		panic(http.ErrAbortHandler)
	}))
	defer dropped.Close()
	body := fmt.Sprintf(`{"epoch":"%d","session_id":%q,"task_id":%q,"attempt":"%d","result":42}`, g.Epoch, g.SessionID, g.TaskID, g.Attempt)
	req, err := http.NewRequest("POST", dropped.URL+"/v2/completions", strings.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer "+reg.Token)
	if resp, err := dropped.Client().Do(req); err == nil {
		resp.Body.Close()
		t.Fatal("response was not lost")
	}
	for range 2 {
		res := completeTask(t, srv.URL, reg, g, 200)
		if !bytes.Contains(res, []byte(`"replayed":true`)) {
			t.Fatal(string(res))
		}
	}
	if v := viewTask(t, srv.URL, r.TaskID); v.State != "completed" || string(v.Result) != "42" {
		t.Fatal(v)
	}
	srv.Close()
	st, err := storage.OpenSchedule(root)
	if err != nil {
		t.Fatal(err)
	}
	ev, err := st.Events(r.TaskID)
	if err != nil || len(ev) != 2 {
		t.Fatal(ev, err)
	}
}
