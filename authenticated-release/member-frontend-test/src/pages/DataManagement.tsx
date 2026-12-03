import { DatasetInventory } from "../components/data-management/DatasetInventory";
import "../styles/data-management.css";
import { PageHeader } from "../components/ui";

export default function DataManagement() {
  return (
    <div className="data-management-page management-dashboard">
      <PageHeader eyebrow="" title="Data Management" />
      <DatasetInventory />
    </div>
  );
}
