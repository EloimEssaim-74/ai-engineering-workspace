from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from ..config import Config, PREFIX
from ..exceptions import InvalidInput, ModelUnavailable
from ..schemas import Key, Vector


def _first_existing(paths: list[Path], label: str) -> Path:
    for path in paths:
        if path.is_file():
            return path
    tried = ", ".join(str(p) for p in paths)
    raise ModelUnavailable(f"{label} not found; tried: {tried}")


def _resolve_positive_int(config: Config, names: tuple[str, ...], label: str) -> int:
    for name in names:
        value = getattr(config, name, None)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    raise ModelUnavailable(
        f"Config missing positive {label}; tried: {', '.join(names)}"
    )


class BGEEmbedding:
    def __init__(self, config: Config = Config()):
        self.config = config
        try:
            base = Path(config.model_dir)
            tokenizer_path = _first_existing(
                [base / "tokenizer.json"], "tokenizer.json"
            )
            model_path = _first_existing(
                [base / "model_quantized.onnx", base / "model.onnx", base / "onnx" / "model.onnx"],
                "model.onnx",
            )
            max_length = _resolve_positive_int(
                config,
                ("max_length", "max_seq_length", "max_tokens"),
                "max sequence length",
            )
            if max_length < 2:
                raise ModelUnavailable(
                    f"max sequence length must be >= 2, got {max_length}"
                )
            dim = _resolve_positive_int(
                config,
                ("dimension",),
                "embedding dimension",
            )

            # Local files only; neither loader performs network access.
            tokenizer = Tokenizer.from_file(str(tokenizer_path))
            tokenizer.enable_truncation(max_length=max_length)
            tokenizer.no_padding()

            session = ort.InferenceSession(
                str(model_path), providers=["CPUExecutionProvider"]
            )
        except ModelUnavailable:
            raise
        except Exception as exc:
            raise ModelUnavailable(
                f"failed to initialize BGE embedding: {exc}"
            ) from exc

        self._tokenizer = tokenizer
        self._session = session
        self._dim = dim

    def encode(self, text: str) -> Vector:
        """Nonblank text -> unit CLS vector. No query prefix here."""
        if not isinstance(text, str) or not text.strip():
            raise InvalidInput("text must not be blank")

        encoding = self._tokenizer.encode(text)
        ids = np.asarray([encoding.ids], dtype=np.int64)
        mask = np.asarray([encoding.attention_mask], dtype=np.int64)
        type_ids = np.asarray([encoding.type_ids], dtype=np.int64)
        if ids.shape != mask.shape or ids.shape != type_ids.shape:
            raise ModelUnavailable(
                "tokenizer produced inconsistent id/mask/type_id shapes"
            )

        feed: dict[str, np.ndarray] = {}
        for inp in self._session.get_inputs():
            name = inp.name
            if name in ("input_ids", "ids"):
                feed[name] = ids
            elif name in ("attention_mask", "mask"):
                feed[name] = mask
            elif name in ("token_type_ids", "segment_ids"):
                feed[name] = type_ids
            else:
                raise ModelUnavailable(f"unsupported model input: {name}")

        try:
            outputs = self._session.run(None, feed)
        except Exception as exc:
            raise ModelUnavailable(
                f"embedding inference failed: {exc}"
            ) from exc

        first = outputs[0]
        if first.ndim != 3 or first.shape[0] != 1:
            raise ModelUnavailable(f"unexpected output shape: {first.shape}")

        vec = first[0, 0, :]
        if vec.shape != (self._dim,):
            raise ModelUnavailable(
                f"embedding dimension mismatch: got {vec.shape[0]}, "
                f"expected {self._dim}"
            )
        if not np.all(np.isfinite(vec)):
            raise ModelUnavailable("embedding contains non-finite values")
        if not np.any(vec != 0):
            raise ModelUnavailable("embedding is all zeros")

        return (vec / np.linalg.norm(vec.astype(np.float64))).tolist()

    def encode_query(self, text: str) -> Vector:
        """Validate before prefixing. Apply PREFIX once to a raw query."""
        if not isinstance(text, str) or not text.strip():
            raise InvalidInput("query must not be blank")
        return self.encode(PREFIX + text)

    def encode_documents(self, docs: dict[Key, str]) -> dict[Key, Vector]:
        """Keep keys and order. No prefix, empty mapping is valid."""
        return {key: self.encode(text) for key, text in docs.items()}
