"""Rules baseline and optional pre-trained sklearn pipeline adapter.
No probability is fabricated. A supplied model must be a trusted joblib artifact with metadata.
joblib/pickle deserialisation executes code: only load artifacts you built. Set MODEL_SHA256 to pin the exact file.
"""
import hashlib, io, json, logging, time
from pathlib import Path
import joblib
from .config import settings
log = logging.getLogger("insiderguard")
class Detector:
    def __init__(self):
        self.pipeline=None; self.metadata={}; self.load_error=None
        if settings.model_path:
            try:
                blob=Path(settings.model_path).read_bytes()
                if settings.model_sha256 and hashlib.sha256(blob).hexdigest()!=settings.model_sha256.lower():
                    raise ValueError("ModelHashMismatch")
                if not settings.model_metadata_path: raise ValueError("MissingMetadataPath")
                meta=json.loads(Path(settings.model_metadata_path).read_text())
                if not isinstance(meta.get("feature_names"),list) or not meta["feature_names"]: raise ValueError("MissingFeatureNames")
                self.pipeline=joblib.load(io.BytesIO(blob))  # hash-checked bytes: no TOCTOU between check and load
                self.metadata=meta
            except Exception as exc:
                self.pipeline=None; self.metadata={}; self.load_error=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                log.error("ML model not loaded (%s); using rules baseline", self.load_error)
    @property
    def available(self): return self.pipeline is not None
    @property
    def positive_labels(self): return {str(x) for x in self.metadata.get("positive_labels",[])}
    def predict(self, features:dict):
        if not self.pipeline: return None
        names=self.metadata["feature_names"]
        row=[[features.get(n,0) for n in names]]
        started=time.perf_counter()
        pred=self.pipeline.predict(row)[0]
        elapsed=(time.perf_counter()-started)*1000
        return {"class":str(pred),"model_name":self.metadata.get("model_name",settings.active_model_name or "Configured model"),"model_version":str(self.metadata.get("model_version","unknown")),"inference_ms":elapsed}
detector=Detector()
