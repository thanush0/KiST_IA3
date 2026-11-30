# InsiderGuard AI
## Machine Learning-Based Insider Threat Detection System for Research Laboratory Environments

**Project Type:** M.Tech Cyber Security Project  
**Application:** Insider Threat Detection and Monitoring  
**Backend:** Python, FastAPI, SQLAlchemy  
**Machine Learning:** Random Forest Classifier  
**Dashboard:** Streamlit  
**Database:** SQLite  

---

## 1. Project Overview

InsiderGuard AI is a security monitoring and insider threat detection system designed for research laboratory environments.

The system monitors authorized endpoint activity, collects system and behavioural metadata, and analyses activity to identify potentially suspicious behaviour.

It uses a combination of:

- Rule-based detection for identifying suspicious activities.
- Machine learning for experimental behavioural analysis.
- A centralized server for collecting and processing endpoint events.
- An administrator dashboard for monitoring computers, users, activities, and security alerts.

The primary objective is to help administrators identify unusual activity and potential insider threats while maintaining privacy-aware monitoring.

## 2. Project Objectives

1. Monitor authorized computer activity in research laboratory environments.
2. Collect endpoint security and behavioural metadata.
3. Detect suspicious activities using predefined security rules.
4. Develop machine-learning-based behavioural analysis.
5. Centralize endpoint events in a database.
6. Provide administrators with a dashboard for monitoring activities and alerts.
7. Maintain historical activity records for security analysis.
8. Support investigation through risk scores, alert details, and audit records.

## 3. System Architecture

The project consists of three major components.

### 3.1 Lab Agent

The Lab Agent runs on monitored endpoint computers.

Responsibilities:

- Collect system health information.
- Monitor login activity metadata.
- Collect USB activity metadata.
- Monitor network activity statistics.
- Collect system activity information.
- Send collected events to the Central Server.
- Support offline event storage and later transmission.

### 3.2 Central Server

The Central Server is the main processing component.

Responsibilities:

- Receive endpoint events through APIs.
- Validate incoming event information.
- Store activity records in SQLite.
- Perform rule-based threat detection.
- Load the configured Random Forest model.
- Provide model and system status information.
- Generate security alerts and predictions.
- Provide APIs for the administrator dashboard.

### 3.3 Administrator Dashboard

The dashboard provides a graphical interface for administrators.

Main functions include:

- Administrator login.
- Computer and endpoint monitoring.
- User activity monitoring.
- Security alert management.
- Risk analysis.
- Prediction monitoring.
- Model status and evaluation information.
- Activity reports and audit information.

## 4. System Architecture Diagram

```text
       Windows Endpoint Computers
       +-------------------------+
       |       Lab Agent         |
       |-------------------------|
       | System Health           |
       | Login Activity          |
       | USB Activity            |
       | Network Activity        |
       | System Activity         |
       +------------+------------+
                    |
                    | HTTP API
                    v
       +-------------------------+
       |      Central Server     |
       |-------------------------|
       | FastAPI Backend         |
       | Event Validation        |
       | Activity Processing     |
       | Rule-Based Detection    |
       | ML Model Detector       |
       +------------+------------+
                    |
                    v
       +-------------------------+
       |       SQLite DB         |
       |-------------------------|
       | Agents                  |
       | Activity Logs           |
       | Predictions             |
       | Alerts                  |
       | Administrators          |
       +-------------------------+
                    |
                    v
       +-------------------------+
       | Administrator Dashboard |
       |-------------------------|
       | Streamlit Interface     |
       | Activity Monitoring     |
       | Alert Management        |
       | Risk Analysis           |
       | Model Status            |
       +-------------------------+
```

## 5. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| FastAPI | Central Server REST API |
| Streamlit | Administrator dashboard |
| SQLAlchemy | Database ORM |
| SQLite | Database storage |
| Pandas | Dataset processing |
| Scikit-learn | Machine learning |
| Random Forest | ML classification algorithm |
| Joblib | Model serialization and loading |
| Uvicorn | ASGI application server |
| Linux Ubuntu | Central Server environment |
| Windows 10 | Endpoint testing environment |
| Kali Linux | Development and testing environment |
| VirtualBox | Virtual machine environment |

## 6. Machine Learning Model

The project includes a Random Forest Classifier named:

**InsiderGuard Random Forest V3**

Model details:

| Parameter | Value |
|---|---|
| Algorithm | Random Forest Classifier |
| Model Version | 3.0 |
| Classification Threshold | 0.645 |
| Training Dataset | CERT Insider Threat Dataset r4.2 |
| Training Records | 198,747 |
| Validation Records | 66,591 |
| Test Records | 65,114 |
| Scikit-learn Training Version | 1.6.1 |

### Model Evaluation Metrics

| Metric | Value |
|---|---:|
| Precision | 15.38% |
| Recall | 33.88% |
| F1 Score | 21.16% |
| PR-AUC | 14.37% |
| ROC-AUC | 89.07% |

These are the metrics recorded in the model metadata. They are not a live evaluation performed by the Central Server.

### Machine Learning Features

The model expects 22 behavioural features, including:

- Logon count
- Logoff count
- Unique computer count
- After-hours activity count
- USB connection count
- USB disconnection count
- File activity count
- Historical average activity values
- Behavioural change values
- Historical data availability indicators

### Model Classification

The configured probability threshold is:

```text
ML Threshold = 0.645
```

The model is loaded through `app/detection.py`, which provides probability prediction functionality.

**Important implementation status:** The Random Forest model successfully loads, but the current event-processing function in `app/main.py` calls the rule-based `analyse(ev)` function. The ML shadow component exists in `app/shadow.py`, but the daily aggregation currently reports `ready_for_v3 = False`. Therefore, the loaded model should not be described as already performing production event classification.

## 7. Rule-Based Detection

The rule-based engine analyses incoming activity events and calculates risk scores.

Examples of detection conditions include:

| Activity | Detection condition |
|---|---|
| Login failures | Multiple failed login attempts |
| Sensitive file access | High number of sensitive file accesses |
| Data transfer | Large data transfer volume |
| USB activity | USB device connection activity |
| File activity | High file creation, modification, or deletion counts |
| Network activity | Unusually high network transfer |
| External connection | External connection activity |
| After-hours activity | Activity outside expected working hours |

### Rule-Based Thresholds

| Risk level | Threshold |
|---|---:|
| LOW | Below configured alert threshold |
| MEDIUM | 35–69 |
| HIGH | 70–100 |

The configured default alert threshold is 35. The actual value can be changed through server configuration.

## 8. Project Directory Structure

```text
InsiderGuard_AI_Release/
|
|-- Lab_Agent/
|   |-- InsiderGuardAI/
|   |   |-- collectors/
|   |   |-- events/
|   |   |-- service/
|   |   |-- agent.py
|   |   |-- main.py
|   |-- installer/
|
|-- Central_Server/
|   |-- app/
|   |   |-- main.py
|   |   |-- config.py
|   |   |-- models.py
|   |   |-- db.py
|   |   |-- engine.py
|   |   |-- detection.py
|   |   |-- aggregation.py
|   |   |-- shadow.py
|   |
|   |-- models/
|   |   |-- insiderguard_rf_v3.joblib
|   |   |-- model_metadata.json
|   |
|   |-- ml_training/
|   |   |-- activity_training_data.csv
|   |
|   |-- data/
|   |   |-- insiderguard.db
|   |
|   |-- tests/
|   |-- requirements.txt
|   |-- .env.example
|   |-- run_linux_macos.sh
|
|-- Administrator_Dashboard/
|   |-- insiderguard_admin/
|       |-- app.py
|       |-- config.py
|       |-- backend/
|       |-- requirements.txt
|
|-- Installer/
|-- Documentation/
|-- Tests/
|-- README.md
|-- Release_Notes.md
```

## 9. Installation and Setup

### 9.1 Requirements

Install the following:

- Python 3.11
- pip
- Ubuntu Linux or compatible Linux environment
- Windows 10 endpoint VM
- VirtualBox (if using virtual machines)

### 9.2 Activate Python Environment

```bash
source ~/InsiderGuard/insiderguard-env/bin/activate
```

### 9.3 Start Central Server

Open Terminal 1:

```bash
cd ~/InsiderGuard/InsiderGuard_AI_Release/Central_Server

source ~/InsiderGuard/insiderguard-env/bin/activate

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Central Server:

```text
http://192.168.56.102:8000
```

API Documentation:

```text
http://192.168.56.102:8000/docs
```

Health Check:

```text
http://192.168.56.102:8000/health
```

### 9.4 Start Administrator Dashboard

Open Terminal 2:

```bash
cd ~/InsiderGuard/InsiderGuard_AI_Release/Administrator_Dashboard/insiderguard_admin

source ~/InsiderGuard/insiderguard-env/bin/activate

streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Dashboard:

```text
http://192.168.56.102:8501
```

Note: The dashboard's backend configuration must be checked to ensure it connects to the Central Server rather than operating in standalone mode.

## 10. Database Design

The project uses SQLite with SQLAlchemy.

Main database tables:

| Table | Purpose |
|---|---|
| agents | Registered endpoint computers |
| activity_logs | Collected endpoint activity |
| predictions | Detection results |
| alerts | Security alerts |
| administrators | Administrator accounts |
| alert_notes | Investigation notes |
| audit_logs | Administrator audit records |

Database location:

```text
Central_Server/data/insiderguard.db
```

### Database Verification

```bash
cd ~/InsiderGuard/InsiderGuard_AI_Release/Central_Server

python - <<'PY'
from sqlalchemy import inspect
from app.db import engine

inspector = inspect(engine)

print("Database tables:")
for table in inspector.get_table_names():
    print("-", table)
PY
```

## 11. API Endpoints

The Central Server provides REST API functionality.

Important endpoints include:

| Endpoint | Purpose |
|---|---|
| `/health` | Server health |
| `/system/status` | System and ML model status |
| `/api/v1/system/config` | System configuration |
| `/docs` | Interactive API documentation |

Additional endpoints are available for agent registration, event ingestion, activity monitoring, alerts, and administrator functions.

Refer to `/docs` for the exact endpoint methods and authentication requirements.

## 12. Testing

The project includes tests for different system components.

Important test areas:

- Activity aggregation.
- ML model adapter.
- Shadow prediction validation.
- Feature validation.
- Invalid input handling.
- Database operations.

Run the tests from the Central Server directory:

```bash
cd ~/InsiderGuard/InsiderGuard_AI_Release/Central_Server

python -m pytest tests/ -v
```

## 13. Security and Privacy Considerations

InsiderGuard AI is designed for authorized security monitoring.

The monitoring approach focuses on metadata and activity statistics.

The system should not collect:

- User passwords.
- Keystrokes.
- Private document contents.
- Private messages.
- Browser passwords.
- Clipboard contents.
- Webcam or microphone recordings.

ML predictions and rule-based alerts are security indicators, not proof of malicious activity. Administrator review is required before taking action.

## 14. Current Implementation Status

| Component | Status |
|---|---|
| Lab Agent | Implemented |
| Central Server | Implemented |
| SQLite database | Implemented |
| Rule-based detection | Implemented |
| Random Forest model file | Available |
| ML model loading | Verified |
| ML probability prediction function | Available |
| Daily activity aggregation | Partially implemented |
| 22-feature historical baseline | Not yet validated |
| Shadow inference integration | Not yet operational with live aggregated data |
| Dashboard | Implemented; Central Server connection requires verification |

## 15. Future Enhancements

1. Complete the 22-feature behavioural aggregation pipeline.
2. Validate historical user behaviour baselines.
3. Integrate Random Forest inference into a controlled shadow evaluation workflow.
4. Evaluate ML performance using representative endpoint data.
5. Improve precision and reduce false-positive alerts.
6. Connect the dashboard fully with the Central Server.
7. Add more detailed activity reports.
8. Improve alert investigation and response workflows.
9. Perform additional security and performance testing.

## 16. Conclusion

InsiderGuard AI provides a centralized approach to monitoring endpoint activity and identifying potentially suspicious behaviour in research laboratory environments.

The system combines endpoint metadata collection, centralized event processing, rule-based detection, a configured Random Forest machine learning model, and an administrator dashboard.

The project establishes a foundation for privacy-aware insider threat monitoring and future development of hybrid rule-based and machine-learning detection.

---

**Project:** InsiderGuard AI  
**Domain:** Cyber Security  
**Focus:** Insider Threat Detection  
**Primary ML Algorithm:** Random Forest Classifier  
**Backend:** FastAPI  
**Dashboard:** Streamlit  
**Database:** SQLite
