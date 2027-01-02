// Command server runs the task coordinator over HTTP/JSON.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"distributed-backend/internal/rpc"
)

const (
	defaultAddr     = "127.0.0.1:8080"
	shutdownTimeout = 5 * time.Second
)

func main() {
	addr := flag.String("addr", defaultAddr, "listen address (loopback recommended)")
	dir := flag.String("data", "tasks.db", "dedicated task directory (empty for ephemeral mode)")
	schedule := flag.String("schedule", "", "M03 initialized schedule root")
	flag.Parse()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	var err error
	if *schedule != "" {
		err = serveScheduling(ctx, *addr, os.Stderr, *schedule, os.Getenv("P03_REGISTER_TOKEN"), os.Getenv("P03_QUERY_TOKEN"))
	} else {
		err = servePersistent(ctx, *addr, os.Stderr, *dir)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "server:", err)
		os.Exit(1)
	}
}

// serve listens on addr and serves the M01 HTTP API until ctx is canceled or the
// server fails. Returning nil means the listener was closed and the port released.
// A listen failure (for example, the port is already bound by another instance)
// returns a non-nil error without disturbing the first instance.
func serve(ctx context.Context, addr string, logW io.Writer) error {
	return servePersistent(ctx, addr, logW, "")
}

func servePersistent(ctx context.Context, addr string, logW io.Writer, dir string) error {
	svc := rpc.NewService()
	if dir != "" {
		var err error
		svc, err = rpc.OpenService(dir)
		if err != nil {
			return fmt.Errorf("open task journal: %w", err)
		}
	}
	return serveHandler(ctx, addr, logW, rpc.NewHandler(svc))
}

func serveScheduling(ctx context.Context, addr string, logW io.Writer, root, register, query string) error {
	host, _, err := net.SplitHostPort(addr)
	if err != nil || net.ParseIP(host) == nil || !net.ParseIP(host).IsLoopback() {
		return fmt.Errorf("schedule requires loopback address")
	}
	svc, err := rpc.OpenScheduling(root, register, query)
	if err != nil {
		return err
	}
	scanCtx, cancel := context.WithCancel(ctx)
	defer cancel()
	done := make(chan struct{})
	go func() {
		defer close(done)
		ticker := time.NewTicker(250 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-scanCtx.Done():
				return
			case <-ticker.C:
				if err := svc.Scan(); err != nil {
					fmt.Fprintln(logW, "scheduler scan:", err)
					return
				}
			}
		}
	}()
	defer func() { cancel(); <-done }()
	return serveHandler(ctx, addr, logW, svc.Handler())
}

func serveHandler(ctx context.Context, addr string, logW io.Writer, handler http.Handler) error {
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		return err
	}
	fmt.Fprintf(logW, "listening on %s\n", ln.Addr())

	srv := &http.Server{
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,
	}
	errCh := make(chan error, 1)
	go func() { errCh <- srv.Serve(ln) }()

	select {
	case err := <-errCh:
		if errors.Is(err, http.ErrServerClosed) {
			return nil
		}
		return err
	case <-ctx.Done():
		shutdownCtx, cancel := context.WithTimeout(context.Background(), shutdownTimeout)
		defer cancel()
		if err := srv.Shutdown(shutdownCtx); err != nil {
			_ = srv.Close()
			<-errCh
			return fmt.Errorf("graceful shutdown: %w", err)
		}
		if err := <-errCh; err != nil && !errors.Is(err, http.ErrServerClosed) {
			return err
		}
		return nil
	}
}
