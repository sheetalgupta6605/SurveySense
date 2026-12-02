import DashboardLayout from "../../components/DashboardLayout";
import ProfileSettingsPanel from "../../components/ProfileSettingsPanel";

export default function AdminProfilePage() {
  return (
    <DashboardLayout title="Admin Profile & Settings">
      <ProfileSettingsPanel />
    </DashboardLayout>
  );
}
