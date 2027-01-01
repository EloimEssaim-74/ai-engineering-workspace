package rpc

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"strings"
)

const contentTypeJSON = "application/json; charset=utf-8"

type submitResponse struct {
	TaskID  string `json:"task_id"`
	Created bool   `json:"created"`
}

type errorEnvelope struct {
	Error errorBody `json:"error"`
}

type errorBody struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

// NewHandler adapts svc to the HTTP/JSON M01 protocol described in docs/api.md.
//
// Routes:
//
//	POST /v1/tasks              submit a task idempotently
//	GET  /v1/tasks/{task_id}    fetch an accepted task
func NewHandler(svc Service) http.Handler {
	return &handler{svc: svc}
}

type handler struct {
	svc Service
}

func (h *handler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	switch {
	case r.URL.Path == "/v1/tasks":
		if r.Method != http.MethodPost {
			w.Header().Set("Allow", http.MethodPost)
			writeError(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "method not allowed")
			return
		}
		h.submit(w, r)
	case strings.HasPrefix(r.URL.Path, "/v1/tasks/"):
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", http.MethodGet)
			writeError(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "method not allowed")
			return
		}
		h.get(w, r)
	default:
		writeError(w, http.StatusNotFound, "NOT_FOUND", "not found")
	}
}

func (h *handler) submit(w http.ResponseWriter, r *http.Request) {
	key, payload, err := decodeSubmitRequest(r)
	if err != nil {
		writeError(w, http.StatusBadRequest, "INVALID_REQUEST", "invalid request body")
		return
	}
	res, err := h.svc.Submit(r.Context(), key, payload)
	if err != nil {
		writeServiceError(w, err)
		return
	}
	writeJSON(w, http.StatusOK, submitResponse{TaskID: res.TaskID, Created: res.Created})
}

func (h *handler) get(w http.ResponseWriter, r *http.Request) {
	taskID := strings.TrimPrefix(r.URL.Path, "/v1/tasks/")
	task, err := h.svc.Get(r.Context(), taskID)
	if err != nil {
		writeServiceError(w, err)
		return
	}
	writeJSON(w, http.StatusOK, task)
}

// decodeSubmitRequest requires a single JSON object with exactly the two members
// "idempotency_key" (string) and "payload" (any JSON value, including null).
// Unknown, missing, case-variant or duplicate-shaped members and trailing data
// are rejected by requiring exactly these two exact keys.
func decodeSubmitRequest(r *http.Request) (string, json.RawMessage, error) {
	dec := json.NewDecoder(r.Body)
	var fields map[string]json.RawMessage
	if err := dec.Decode(&fields); err != nil {
		return "", nil, ErrInvalidRequest
	}
	if err := ensureEOF(dec); err != nil {
		return "", nil, err
	}
	if len(fields) != 2 {
		return "", nil, ErrInvalidRequest
	}
	keyRaw, ok := fields["idempotency_key"]
	if !ok {
		return "", nil, ErrInvalidRequest
	}
	payload, ok := fields["payload"]
	if !ok || len(payload) == 0 {
		return "", nil, ErrInvalidRequest
	}
	var key string
	if err := json.Unmarshal(keyRaw, &key); err != nil {
		return "", nil, ErrInvalidRequest
	}
	return key, payload, nil
}

func writeServiceError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, ErrInvalidRequest):
		writeError(w, http.StatusBadRequest, "INVALID_REQUEST", "invalid request")
	case errors.Is(err, ErrIdempotencyConflict):
		writeError(w, http.StatusConflict, "IDEMPOTENCY_CONFLICT", "idempotency key is already bound to a different payload")
	case errors.Is(err, ErrTaskNotFound):
		writeError(w, http.StatusNotFound, "TASK_NOT_FOUND", "task not found")
	case errors.Is(err, context.Canceled), errors.Is(err, context.DeadlineExceeded):
		// The client is usually gone already; this is a defensive non-success
		// status for callers that can still observe a response.
		writeError(w, http.StatusInternalServerError, "INTERNAL", "request canceled")
	default:
		writeError(w, http.StatusInternalServerError, "INTERNAL", "internal error")
	}
}

func writeError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, errorEnvelope{Error: errorBody{Code: code, Message: message}})
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	body, err := json.Marshal(v)
	if err != nil {
		status = http.StatusInternalServerError
		body = []byte(`{"error":{"code":"INTERNAL","message":"internal error"}}`)
	}
	w.Header().Set("Content-Type", contentTypeJSON)
	w.WriteHeader(status)
	_, _ = w.Write(body)
	_, _ = w.Write([]byte("\n"))
}
