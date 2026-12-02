import { useState } from "react";
import { Link } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import PasswordInput from "../../components/PasswordInput";
import AccountGreeting from "../../components/AccountGreeting";

export default function RegisterPage({ onSwitch }) {
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone_number: "",
    password: "",
    address_city: "",
  });
  const [profilePhoto, setProfilePhoto] = useState(null);
  const [supportingDoc, setSupportingDoc] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess(null);
    setLoading(true);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => {
        if (v) fd.append(k, v);
      });
      if (profilePhoto) fd.append("profile_photo", profilePhoto);
      if (supportingDoc) fd.append("supporting_document", supportingDoc);

      const res = await api.post("/auth/register", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setSuccess(res.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Registration failed."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card" style={{ maxWidth: "560px" }}>
        <h2 style={{ fontSize: "24px", color: "var(--emerald-900)", marginBottom: "6px" }}>
          Surveyor Registration
        </h2>
        <p style={{ fontSize: "14px", color: "var(--text-secondary)", marginBottom: "20px" }}>
          Register as a field surveyor. Your account will require email verification and admin approval.
        </p>
        {onSwitch && <AccountGreeting register />}

        {error && <div className="alert alert-error">{error}</div>}
        {success && (
          <div className={`alert ${success.email_sent ? "alert-success" : "alert-error"}`}>
            <div style={{ fontWeight: 600, marginBottom: "6px" }}>{success.message}</div>
            <div style={{ marginTop: "10px" }}>
              <Link
                to={`/verify-email?email=${encodeURIComponent(form.email)}`}
                className="btn btn-primary btn-sm"
              >
                Verify Email Now
              </Link>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="grid-2">
            <div className="form-group">
              <label>Full Name *</label>
              <input
                className="form-control"
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Email Address *</label>
              <input
                type="email"
                className="form-control"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </div>
          </div>

          <div className="grid-2">
            <div className="form-group">
              <label>Phone Number (optional)</label>
              <input
                className="form-control"
                value={form.phone_number}
                onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Password (min 8 chars) *</label>
              <PasswordInput
                className="form-control"
                required
                minLength={8}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
            </div>
          </div>

          <div className="form-group">
            <label>Address / City</label>
            <input
              className="form-control"
              value={form.address_city}
              onChange={(e) => setForm({ ...form, address_city: e.target.value })}
            />
          </div>

          {/* <div className="grid-2">
            <div className="form-group">
              <label>Profile Photograph (Optional)</label>
              <input
                type="file"
                accept=".jpg,.jpeg,.png,.webp"
                className="form-control"
                onChange={(e) => setProfilePhoto(e.target.files?.[0] || null)}
              />
            </div>
            <div className="form-group">
              <label>Supporting Document (Optional)</label>
              <input
                type="file"
                accept=".pdf,.jpg,.jpeg,.png"
                className="form-control"
                onChange={(e) => setSupportingDoc(e.target.files?.[0] || null)}
              />
            </div>
          </div> */}

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Submitting Registration..." : "Create Surveyor Account"}
          </button>
        </form>

        <div style={{ marginTop: "18px", fontSize: "14px", textAlign: "center", color: "var(--text-secondary)" }}>
          Already registered? <Link to="/login" onClick={onSwitch ? (e) => { e.preventDefault(); onSwitch("login"); } : undefined}>Sign in</Link>
        </div>
      </div>
    </div>
  );
}
