import { useEffect, useState } from "react";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

export default function TeamsPermissionsPage() {
  const [tab, setTab] = useState("teams");
  const [teams, setTeams] = useState([]);
  const [users, setUsers] = useState([]);
  const [surveys, setSurveys] = useState([]);
  const [permCatalog, setPermCatalog] = useState([]);

  const [newTeam, setNewTeam] = useState({ name: "", region: "", description: "" });
  const [memberForm, setMemberForm] = useState({ teamId: "", userId: "", teamRole: "member" });

  const [selectedUserId, setSelectedUserId] = useState("");
  const [userPerms, setUserPerms] = useState([]);

  const [selectedSurveyId, setSelectedSurveyId] = useState("");
  const [collaborators, setCollaborators] = useState([]);
  const [collabForm, setCollabForm] = useState({
    user_id: "",
    can_edit: false,
    can_view_responses: true,
    can_verify_responses: false,
  });

  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useAutoDismiss(msg, setMsg);

  const loadBase = async () => {
    setErr("");
    try {
      const [tRes, uRes, sRes, pRes] = await Promise.all([
        api.get("/admin/teams"),
        api.get("/admin/users", { params: { page_size: 100 } }),
        api.get("/admin/surveys", { params: { page_size: 100 } }),
        api.get("/admin/permissions/catalog"),
      ]);
      setTeams(tRes.data || []);
      setUsers(uRes.data?.items || []);
      setSurveys(sRes.data?.items || []);
      setPermCatalog(pRes.data || []);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load teams and permissions."));
    }
  };

  useEffect(() => {
    loadBase();
  }, []);

  const loadUserPerms = async (uid) => {
    setSelectedUserId(uid);
    if (!uid) {
      setUserPerms([]);
      return;
    }
    try {
      const res = await api.get(`/admin/users/${uid}/permissions`);
      setUserPerms(res.data || []);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load user permissions."));
    }
  };

  const loadCollaborators = async (sid) => {
    setSelectedSurveyId(sid);
    if (!sid) {
      setCollaborators([]);
      return;
    }
    try {
      const res = await api.get(`/admin/surveys/${sid}/collaborators`);
      setCollaborators(res.data || []);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load collaborators."));
    }
  };

  const handleCreateTeam = async (e) => {
    e.preventDefault();
    setErr(""); setMsg("");
    try {
      await api.post("/admin/teams", newTeam);
      setNewTeam({ name: "", region: "", description: "" });
      setMsg("Team created successfully.");
      await loadBase();
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to create team."));
    }
  };

  const handleAddMember = async (e) => {
    e.preventDefault();
    if (!memberForm.teamId || !memberForm.userId) return;
    setErr(""); setMsg("");
    try {
      await api.post(`/admin/teams/${memberForm.teamId}/members`, {
        user_id: Number(memberForm.userId),
        team_role: memberForm.teamRole,
      });
      setMsg("Member added/updated.");
      await loadBase();
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to add team member."));
    }
  };

  const handleRemoveMember = async (teamId, userId) => {
    setErr(""); setMsg("");
    try {
      await api.delete(`/admin/teams/${teamId}/members/${userId}`);
      setMsg("Member removed.");
      await loadBase();
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to remove member."));
    }
  };

  const togglePermission = async (code, currentlyGranted) => {
    if (!selectedUserId) return;
    setErr(""); setMsg("");
    try {
      if (currentlyGranted) {
        await api.delete(`/admin/users/${selectedUserId}/permissions/${encodeURIComponent(code)}`);
      } else {
        await api.post(`/admin/users/${selectedUserId}/permissions`, { permission_code: code });
      }
      await loadUserPerms(selectedUserId);
      setMsg(`Permission '${code}' ${currentlyGranted ? "revoked" : "granted"}.`);
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to update permission."));
    }
  };

  const handleAddCollaborator = async (e) => {
    e.preventDefault();
    if (!selectedSurveyId || !collabForm.user_id) return;
    setErr(""); setMsg("");
    try {
      await api.post(`/admin/surveys/${selectedSurveyId}/collaborators`, {
        ...collabForm,
        user_id: Number(collabForm.user_id),
      });
      setMsg("Collaborator saved.");
      await loadCollaborators(selectedSurveyId);
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to save collaborator."));
    }
  };

  const handleRemoveCollaborator = async (uid) => {
    setErr(""); setMsg("");
    try {
      await api.delete(`/admin/surveys/${selectedSurveyId}/collaborators/${uid}`);
      await loadCollaborators(selectedSurveyId);
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to remove collaborator."));
    }
  };

  return (
    <DashboardLayout title="Teams and Access">
      <div style={{ display: "flex", gap: "8px", marginBottom: "16px", flexWrap: "wrap" }}>
        {/* <button className={`btn ${tab === "teams" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("teams")}>
          Field Teams ({teams.length})
        </button> */}
        
      
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}

      {tab === "teams" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "16px", alignItems: "start" }}>
          <div className="card">
            <h3 style={{ fontSize: "16px", marginBottom: "12px", color: "var(--emerald-900)" }}>Create New Team</h3>
            <form onSubmit={handleCreateTeam}>
              <div className="form-group">
                <label>Team Name</label>
                <input className="form-control" required value={newTeam.name}
                  onChange={(e) => setNewTeam({ ...newTeam, name: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Region / Zone</label>
                <input className="form-control" value={newTeam.region}
                  onChange={(e) => setNewTeam({ ...newTeam, region: e.target.value })} />
              </div>
              <div className="form-group">
                <label>Description</label>
                <textarea className="form-control" rows={2} value={newTeam.description}
                  onChange={(e) => setNewTeam({ ...newTeam, description: e.target.value })} />
              </div>
              <button className="btn btn-primary" type="submit">Create Team</button>
            </form>
          </div>

          <div className="card">
            <h3 style={{ fontSize: "16px", marginBottom: "12px", color: "var(--emerald-900)" }}>Add Member to Team</h3>
            <form onSubmit={handleAddMember}>
              <div className="form-group">
                <label>Team</label>
                <select className="form-control" required value={memberForm.teamId}
                  onChange={(e) => setMemberForm({ ...memberForm, teamId: e.target.value })}>
                  <option value="">Select team...</option>
                  {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </select>
              </div>
              <div className="form-group">
                <label>User</label>
                <select className="form-control" required value={memberForm.userId}
                  onChange={(e) => setMemberForm({ ...memberForm, userId: e.target.value })}>
                  <option value="">Select user...</option>
                  {users.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({u.role})</option>)}
                </select>
              </div>
              <div className="form-group">
                <label>Team Role</label>
                <select className="form-control" value={memberForm.teamRole}
                  onChange={(e) => setMemberForm({ ...memberForm, teamRole: e.target.value })}>
                  <option value="member">Member</option>
                  <option value="lead">Team Lead</option>
                  <option value="reviewer">Reviewer</option>
                </select>
              </div>
              <button className="btn btn-primary" type="submit">Add / Update Member</button>
            </form>
          </div>

          <div className="card" style={{ gridColumn: "1 / -1" }}>
            <h3 style={{ fontSize: "16px", marginBottom: "12px", color: "var(--emerald-900)" }}>All Teams</h3>
            {teams.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "13px" }}>No teams created yet.</p>
            ) : (
              teams.map((t) => (
                <div key={t.id} style={{ padding: "12px 0", borderBottom: "1px solid var(--border)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <strong>{t.name}</strong> {t.region && <span className="badge badge-published">{t.region}</span>}
                      {t.description && <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>{t.description}</div>}
                    </div>
                  </div>
                  <div style={{ marginTop: "8px", display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    {t.members.map((m) => (
                      <span key={m.id} className="badge badge-pending" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                        {m.user_name} ({m.team_role})
                        <button type="button" onClick={() => handleRemoveMember(t.id, m.user_id)}
                          style={{ border: "none", background: "transparent", cursor: "pointer", fontWeight: 700 }}>
                          ×
                        </button>
                      </span>
                    ))}
                    {t.members.length === 0 && <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>No members yet</span>}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "permissions" && (
        <div className="card">
          <h3 style={{ fontSize: "16px", marginBottom: "12px", color: "var(--emerald-900)" }}>User Permission Matrix</h3>
          <div className="form-group" style={{ maxWidth: "360px" }}>
            <label>Select User</label>
            <select className="form-control" value={selectedUserId} onChange={(e) => loadUserPerms(e.target.value)}>
              <option value="">Choose a user...</option>
              {users.map((u) => <option key={u.id} value={u.id}>{u.full_name} — {u.email} ({u.role})</option>)}
            </select>
          </div>

          {selectedUserId && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: "10px", marginTop: "14px" }}>
              {permCatalog.map((p) => {
                const granted = userPerms.some((up) => up.permission_code === p.code);
                return (
                  <label
                    key={p.code}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "10px",
                      padding: "10px 12px",
                      border: "1px solid var(--border)",
                      borderRadius: "8px",
                      cursor: "pointer",
                      background: granted ? "var(--soft-mint)" : "var(--surface)",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={granted}
                      onChange={() => togglePermission(p.code, granted)}
                    />
                    <div>
                      <div style={{ fontWeight: 600, fontSize: "13px" }}>{p.code}</div>
                      <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>{p.name}</div>
                    </div>
                  </label>
                );
              })}
            </div>
          )}
        </div>
      )}

      {tab === "collaborators" && (
        <div className="card">
          <h3 style={{ fontSize: "16px", marginBottom: "12px", color: "var(--emerald-900)" }}>Survey Collaborators</h3>
          <div className="form-group" style={{ maxWidth: "360px" }}>
            <label>Select Survey</label>
            <select className="form-control" value={selectedSurveyId} onChange={(e) => loadCollaborators(e.target.value)}>
              <option value="">Choose a survey...</option>
              {surveys.map((s) => <option key={s.id} value={s.id}>{s.title} ({s.status})</option>)}
            </select>
          </div>

          {selectedSurveyId && (
            <>
              <form onSubmit={handleAddCollaborator} style={{ display: "flex", gap: "12px", flexWrap: "wrap", alignItems: "center", marginBottom: "16px" }}>
                <select className="form-control" style={{ maxWidth: "240px" }} required value={collabForm.user_id}
                  onChange={(e) => setCollabForm({ ...collabForm, user_id: e.target.value })}>
                  <option value="">Select user...</option>
                  {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                </select>
                <label><input type="checkbox" checked={collabForm.can_edit} onChange={(e) => setCollabForm({ ...collabForm, can_edit: e.target.checked })} /> Can Edit</label>
                <label><input type="checkbox" checked={collabForm.can_view_responses} onChange={(e) => setCollabForm({ ...collabForm, can_view_responses: e.target.checked })} /> View Responses</label>
                <label><input type="checkbox" checked={collabForm.can_verify_responses} onChange={(e) => setCollabForm({ ...collabForm, can_verify_responses: e.target.checked })} /> Verify Responses</label>
                <button className="btn btn-primary btn-sm" type="submit">Save Collaborator</button>
              </form>

              <table className="table">
                <thead>
                  <tr>
                    <th>User</th>
                    <th>Edit</th>
                    <th>View Responses</th>
                    <th>Verify</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {collaborators.map((c) => (
                    <tr key={c.id}>
                      <td>{c.user_name} ({c.user_email})</td>
                      <td>{c.can_edit ? "Yes" : "No"}</td>
                      <td>{c.can_view_responses ? "Yes" : "No"}</td>
                      <td>{c.can_verify_responses ? "Yes" : "No"}</td>
                      <td>
                        <button className="btn btn-danger btn-sm" onClick={() => handleRemoveCollaborator(c.user_id)}>
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                  {collaborators.length === 0 && (
                    <tr><td colSpan={5} style={{ textAlign: "center", color: "var(--text-muted)" }}>No collaborators assigned.</td></tr>
                  )}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}
    </DashboardLayout>
  );
}
