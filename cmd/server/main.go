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
	flag.Parse()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	if err := servePersistent(ctx, *addr, os.Stderr, *dir); err != nil {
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
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		return err
	}
	fmt.Fprintf(logW, "listening on %s\n", ln.Addr())

	srv := &http.Server{
		Handler:           rpc.NewHandler(svc),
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
