import { Link } from "react-router-dom";
import { ArrowRight, Building2, Package, Users } from "lucide-react";
import { Card, PageHeader, ScenarioBadge } from "../components/ui";
import type { Scenario } from "../types";
function Network({ scenario }: { scenario: Scenario }) {
  return (
    <div className={`network ${scenario.toLowerCase()}`}>
      <div className="network-node">
        <Package size={23} />
        <strong>Supplier</strong>
      </div>
      <ArrowRight />
      <div className="network-hub">
        <Building2 size={15} />
        {scenario === "Centralized" ? "Manila" : "Regional locations"}
      </div>
      <ArrowRight />
      <div className="network-node">
        <Users size={23} />
        <strong>Customers</strong>
      </div>
    </div>
  );
}
export default function DistributionModels() {
  return (
    <>
      <PageHeader
        eyebrow="SIMULATION"
        title="Distribution Models"
        action={
          <Link className="primary" to="/simulation">
            Set up comparison <ArrowRight size={16} />
          </Link>
        }
      />
      <div className="grid">
        {(["Centralized", "Decentralized"] as Scenario[]).map((s) => (
          <Card key={s}>
            <div className={`scenario-card-title ${s.toLowerCase()}`}>
              <ScenarioBadge scenario={s} />
            </div>
            <Network scenario={s} />
          </Card>
        ))}
      </div>
      <div className="demand-banner">
        <strong>Same forecast. Two configurations.</strong>
        <Link className="secondary" to="/assumptions">
          View Data & Assumptions <ArrowRight size={16} />
        </Link>
      </div>
    </>
  );
}
