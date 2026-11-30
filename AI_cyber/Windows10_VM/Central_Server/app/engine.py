import logging
from uuid import uuid4
from .detection import detector
from .config import settings
log=logging.getLogger("insiderguard")
def analyse(event):
    m=event.metadata or {}; reasons=[]; score=0
    et=event.event_type
    def number(key): 
        try: return float(m.get(key,0) or 0)
        except (TypeError,ValueError): return 0
    if et=="LOGIN_ACTIVITY":
        counts=m.get("interval_counts",{}) if isinstance(m.get("interval_counts",{}),dict) else {}
        failures=float(counts.get("login_failure",0) or 0)
        successes=float(counts.get("login_success",0) or 0)
        if failures>=5: score+=35; reasons.append("Repeated login failures in agent reporting interval")
        elif failures>=3: score+=20; reasons.append("Multiple login failures in agent reporting interval")
    if et=="LOGIN_FAILURE":
        failures=number("failed_login_count") or 1
        if failures>=5: score+=35; reasons.append("Repeated login failures")
        elif failures>=3: score+=20; reasons.append("Multiple login failures")
    if et in {"SENSITIVE_RESOURCE_ACCESS","FILE_ACCESS"}:
        sensitive=number("sensitive_files_accessed")
        if sensitive>=5: score+=35; reasons.append("Elevated sensitive resource access count")
        elif sensitive>0: score+=15; reasons.append("Sensitive resource access recorded")
    if et in {"DATA_TRANSFER","USB_TRANSFER"}:
        mb=number("data_transfer_mb")
        if mb>=500: score+=40; reasons.append("Large data transfer volume")
        elif mb>=100: score+=25; reasons.append("Elevated data transfer volume")
    if et=="USB_CONNECTED": score+=10; reasons.append("USB device connected")
    if et=="USB_ACTIVITY" and number("connected_count")>0:
        score+=10; reasons.append("Removable USB volume connected")
    if et=="FILE_ACTIVITY":
        counts=m.get("interval_counts",{}) if isinstance(m.get("interval_counts",{}),dict) else {}
        changed=sum(float(counts.get(k,0) or 0) for k in ("created","modified","deleted"))
        if changed>=100: score+=15; reasons.append("High file-change activity in configured monitoring scope")
    if et=="NETWORK_ACTIVITY":
        total_bytes=number("interval_upload_bytes")+number("interval_download_bytes")
        transfer_mb=total_bytes/(1024*1024)
        if transfer_mb>=500: score+=30; reasons.append("High host-wide network transfer volume")
        elif transfer_mb>=100: score+=15; reasons.append("Elevated host-wide network transfer volume")
    if et=="EXTERNAL_CONNECTION": score+=20; reasons.append("External connection recorded")
    if et=="AFTER_HOURS_ACTIVITY" or bool(m.get("is_after_hours")):
        score+=15; reasons.append("After-hours activity")
    if et=="LOGIN_SUCCESS": score=max(0,score)
    score=min(100,score)
    ml=None
    if detector.available:
        try: ml=detector.predict(m)
        except Exception as exc:  # a broken/mismatched model must never block ingestion
            log.error("ML inference failed (%s); falling back to rules baseline for this event",type(exc).__name__)
    if ml and ml["class"] in detector.positive_labels:
        # Operator-declared positive class: the model flag drives an investigation alert (>= MEDIUM). Still an indicator, not proof.
        score=max(score,settings.alert_min_score); reasons.append("Model flagged activity for review (uncalibrated model label)")
    score=min(100,score)
    rule_class="Suspicious Activity" if score>=settings.alert_min_score else "Normal Activity"
    if ml:
        # Preserve the actual model label; rule score remains a transparent contextual score.
        predicted=ml["class"]
        model_name,model_version,inference_ms=ml["model_name"],ml["model_version"],ml["inference_ms"]
    else:
        predicted=rule_class; model_name="Rules baseline"; model_version="1.0"; inference_ms=0.0
    level="HIGH" if score>=70 else "MEDIUM" if score>=settings.alert_min_score else "LOW"
    return {"prediction_id":"PRED_"+uuid4().hex[:16],"predicted_class":predicted,"risk_level":level,"risk_score":score,"risk_reasons":reasons,"model_name":model_name,"model_version":model_version,"inference_ms":inference_ms}
