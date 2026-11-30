# ProofPass v1.0.0 – Demonstration Guide

This guide outlines the step-by-step procedure to demonstrate ProofPass end-to-end, covering all four user roles and the zero-knowledge proof verification workflow.

---

## Preparation
Ensure the backend and frontend are running:
```bash
# Terminal 1: Backend
cd ~/ProofPass/backend
source ~/miniconda3/etc/profile.d/conda.sh && conda activate ai
uvicorn app.main:app --reload --port 8000

# Terminal 2: Frontend
cd ~/ProofPass/frontend
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Step-by-Step Demonstration Workflow

### 1. Platform Administrator Review
1. Log in with the pre-provisioned administrator account (created via CLI: `python -m app.cli create-admin admin@proofpass.example "Platform Admin" "password123"`).
2. Navigate to **Merchant review** (`/app/admin`).
3. View pending college and merchant applications.
4. Click **Approve** on a pending college application and a merchant application.
5. Verify that audit log entries appear in the **Audit Logs** tab.

### 2. College Credential Issuance & Claiming
1. Register a new college account (`/register`) selecting the college role or via `/api/colleges/register`.
2. As an administrator, approve the college.
3. Log in as the college (`/app/issuer`), create a credential schema (e.g., "Student ID" with date of birth and verified status).
4. Issue a credential to a student email address (e.g., `student@example.com`).
5. (In development mode, check console output or mail outbox for the claim link).
6. Register a student account with email `student@example.com`, verify the email, and open the claim link to store the credential securely in the digital wallet (`/app/wallet`).

### 3. Merchant Rule Creation & Verification Check
1. Register a merchant account (`/register/merchant`), wait for or simulate administrator approval.
2. In the merchant dashboard (`/app/merchant`), configure a student discount rule (e.g., age $\ge$ 18) and a 15% discount.
3. Open the simulated demonstration shop (`/shop/<merchant_id>`).
4. Add items to the cart and click **Verify student discount**.
5. The student is prompted to review the verification request:
   - Sees the merchant's name and requested eligibility conditions.
   - Confirms that the merchant learns *only* `ELIGIBLE` or `NOT_ELIGIBLE`.
6. Click **Approve and prove**. The browser generates the Groth16 zero-knowledge proof locally.
7. The backend cryptographically verifies the proof and returns `ELIGIBLE`.
8. The shop instantly applies the 15% discount to the cart totals.
9. Attempting to replay the same proof returns HTTP 409 (Replay rejected).
