import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  createSimulation,
  fetchHealth,
  fetchMetadata,
  fetchSimulation,
} from "./api/client";
import { SimulationToolbar } from "./components/layout/SimulationToolbar";
import { TopGlobalBar } from "./components/layout/TopGlobalBar";
import { MeshSimulatorWorkspace } from "./components/workspaces/MeshSimulatorWorkspace";
import { CustomTopologyWorkspace } from "./components/workspaces/custom/CustomTopologyWorkspace";
import { ExperimentManagerWorkspace } from "./components/workspaces/experiments/ExperimentManagerWorkspace";
import { IdentityInvestigationWorkspace } from "./components/workspaces/identity/IdentityInvestigationWorkspace";
import { GraphForensicsWorkspace } from "./components/workspaces/graph/GraphForensicsWorkspace";
import { TimingDataWorkspace } from "./components/workspaces/timing/TimingDataWorkspace";
import { useWorkbenchStore } from "./store/workbenchStore";

export function App() {
  const workspace = useWorkbenchStore((s) => s.workspace);
  const config = useWorkbenchStore((s) => s.config);
  const perspective = useWorkbenchStore((s) => s.perspective);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
  });

  const metadataQuery = useQuery({
    queryKey: ["metadata"],
    queryFn: fetchMetadata,
    staleTime: Infinity,
  });

  // Step 1 of REST lifecycle: POST /api/v1/simulations to create/resolve deterministic run_id
  const createRunQuery = useQuery({
    queryKey: ["simulation-create", config],
    queryFn: () => createSimulation(config),
    enabled: workspace === "simulator",
    placeholderData: keepPreviousData,
    staleTime: Infinity,
  });

  const runId = createRunQuery.data?.run_id;

  // Step 2: GET /api/v1/simulations/{run_id}?perspective=... (strictly scoped on server)
  const simDataQuery = useQuery({
    queryKey: ["simulation-view", runId, perspective],
    queryFn: () => fetchSimulation(runId as string, perspective),
    enabled: workspace === "simulator" && Boolean(runId),
    // Never retain Evaluator data across a switch into Observer (Public) perspective.
    placeholderData: (prev) =>
      prev && (perspective !== "observer" || prev.perspective === "observer")
        ? prev
        : undefined,
    staleTime: Infinity,
  });

  const combinedError = (createRunQuery.error ?? simDataQuery.error) as Error | null;

  return (
    <div className="wb-root">
      <TopGlobalBar
        health={healthQuery.data}
        healthError={Boolean(healthQuery.error)}
      />

      {workspace === "simulator" ? (
        <div className="wb-body">
          <SimulationToolbar
            metadata={metadataQuery.data}
            isFetching={createRunQuery.isFetching || simDataQuery.isFetching}
            onRerun={() => {
              void createRunQuery.refetch();
            }}
          />
          <MeshSimulatorWorkspace
            data={simDataQuery.data}
            isLoading={createRunQuery.isLoading || simDataQuery.isLoading}
            error={combinedError}
          />
        </div>
      ) : workspace === "custom_topology" ? (
        <div className="wb-body">
          <CustomTopologyWorkspace />
        </div>
      ) : workspace === "experiments" ? (
        <div className="wb-body">
          <ExperimentManagerWorkspace />
        </div>
      ) : workspace === "identity" ? (
        <div className="wb-body">
          <IdentityInvestigationWorkspace />
        </div>
      ) : workspace === "graph" ? (
        <div className="wb-body">
          <GraphForensicsWorkspace />
        </div>
      ) : (
        <div className="wb-body">
          <TimingDataWorkspace />
        </div>
      )}
    </div>
  );
}

export default App;
