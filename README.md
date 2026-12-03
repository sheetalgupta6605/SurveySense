# Smart Survey & Live Field Survey Management System

A full-stack field survey platform with role-based access control, dynamic survey builder, GPS-verified field sessions, offline IndexedDB synchronization, live team tracking via WebSockets, Recharts analytics, and PDF and Excel reporting.

---

## Tech Stack

- **Frontend:** React, Vite, JavaScript, React Router, Axios, Recharts, Leaflet + OpenStreetMap, PWA (Service Worker + IndexedDB offline queue)
- **Backend:** Python 3.12, FastAPI, REST + WebSockets, JWT, bcrypt
- **Database:** MySQL 8+, SQLAlchemy, Alembic migrations
- **Reporting:** ReportLab PDF reports and openpyxl Excel response exports

---

## Prerequisites

- **Python** 3.12+
- **Node.js** 18+ and npm
- **MySQL** 8.0+ running locally (default `127.0.0.1:3306`, database `smart_survey`)

---

## Backend Setup

1. Navigate to the backend directory and create/activate a virtual environment:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

3. Configure environment variables:
   - Copy `backend\.env.example` to `backend\.env` and set your MySQL credentials (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`) and `JWT_SECRET_KEY`.

4. Run Alembic database migrations:
   ```powershell
   $env:PYTHONPATH="."
   .\.venv\Scripts\alembic.exe upgrade head
   ```

5. Start the FastAPI server:
   ```powershell
   $env:PYTHONPATH="."
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
   ```

- **API Base URL:** `http://localhost:8000/api/v1`
- **Health Check:** `GET http://localhost:8000/api/v1/health`

---

## Frontend Setup

1. Navigate to the frontend directory and install packages:
   ```powershell
   cd frontend
   npm install
   ```

2. Configure environment variables:
   - Copy `frontend\.env.example` to `frontend\.env`.

3. Start the development server or build for production:
   ```powershell
   npm run dev
   # or
   npm run build
   ```

---

## Default Admin Credentials (Development Only)

- **Email:** `admin@smartsurvey.com`
- **Password:** `Admin@123456`

*(Configured via `DEFAULT_ADMIN_EMAIL` and `DEFAULT_ADMIN_PASSWORD` in `backend/.env`.)*

---

## Phase Summary

| Phase | Delivered Features |
|---|---|
| **Phase 1** | Authentication (JWT + bcrypt), surveyor registration & email OTP verification, admin approval/rejection, role & granular permission management, profile & activity logs |
| **Phase 2** | Dynamic survey builder (8 question types), survey publishing, surveyor assignments, GPS-tagged field sessions, anonymous response collection, response verification, offline IndexedDB queue |
| **Phase 3** | Field teams & membership management, survey collaborators, real-time notifications & reminders, WebSocket live surveyor tracking & admin Leaflet/OSM map |
| **Phase 4** | Real-time MySQL-backed Recharts analytics dashboard, ReportLab PDF reports (inline preview, download, 7-day JWT share link, email delivery), security headers middleware |

---

## WebSocket Endpoints

- **Admin Live Tracking / Notifications:** `ws://localhost:8000/api/v1/ws/...` (authenticated via JWT query/header as configured in the WebSocket router for live field session location updates and real-time notifications).

---

## Report exports

Survey reports are generated server-side with ReportLab (`backend/app/services/pdf_service.py`):
- Inline preview: `GET /api/v1/admin/reports/survey/{survey_id}/pdf`
- Attachment download: `GET /api/v1/admin/reports/survey/{survey_id}/pdf?download=true`
- 7-day shareable public link: `POST /api/v1/admin/reports/survey/{survey_id}/share` → `GET /api/v1/reports/shared/{token}`
- Email share link: `POST /api/v1/admin/reports/survey/{survey_id}/email`
- Administrators can select surveys and export filtered response records from the Responses page as an Excel workbook with one worksheet per survey. Each sheet includes response location, coordinates and dynamic survey answers. Dates are shown in India time. The area/district filter searches assignment areas (or the survey target area when no assignment is recorded). Identifying details collected by survey questions appear as answers.

---

## PWA & Offline Usage

The frontend registers a PWA Service Worker and uses IndexedDB to queue field survey submissions when offline. Once connectivity is restored, queued responses sync automatically using idempotent `sync_id` keys to prevent duplicate submissions.
