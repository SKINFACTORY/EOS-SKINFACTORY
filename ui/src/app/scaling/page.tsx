"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

type Proposal = {
  id: string;
  target: string;
  action: string;
  from_replicas: number;
  to_replicas: number;
  mode: string;
  proposal_hash: string;
  status: string;
};

const STATUS_LABEL: Record<string, string> = {
  DRY_RUN: "Solo registro (dry_run)",
  PENDING_APPROVAL: "Pendiente de aprobación",
  APPROVED: "Aprobada (no aplicada)",
  APPLIED: "Aplicada (simulada, sin cambios reales)",
  REJECTED: "Rechazada",
};

async function errorText(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : `Error ${response.status}`;
  } catch {
    return `Error ${response.status}`;
  }
}

export default function ScalingPage() {
  const [proposals, setProposals] = useState<Proposal[]>([]);
  // El token de aprobación solo vive en memoria: no se guarda en el navegador.
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const response = await fetch("/api/scaling/proposals");
    if (response.ok) setProposals((await response.json()) as Proposal[]);
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function approve(proposal: Proposal) {
    setError(null);
    const response = await fetch(`/api/scaling/proposals/${proposal.id}/approve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-EOS-Approval-Token": token,
      },
      // Se aprueba el hash que se está viendo; si cambió, el servidor responde 409.
      body: JSON.stringify({ proposal_hash: proposal.proposal_hash }),
    });
    if (!response.ok) setError(await errorText(response));
    await refresh();
  }

  async function reject(proposal: Proposal) {
    setError(null);
    const response = await fetch(`/api/scaling/proposals/${proposal.id}/reject`, {
      method: "POST",
      headers: { "X-EOS-Approval-Token": token },
    });
    if (!response.ok) setError(await errorText(response));
    await refresh();
  }

  return (
    <main className="mx-auto w-full max-w-4xl px-4 py-8">
      <header className="mb-6 flex items-center justify-between border-b border-slate-800 pb-5">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.25em] text-cyan-400">
            EOS SKINFACTORY
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-white">Propuestas de escalado</h1>
        </div>
        <Link className="text-sm text-slate-300 hover:text-white" href="/">
          ← Chat
        </Link>
      </header>

      <p className="mb-4 rounded-lg border border-amber-900 bg-amber-950/40 p-3 text-sm text-amber-200">
        Fase 5 en modo propuesta: aprobar una propuesta todavía no cambia réplicas
        en ningún servicio.
      </p>

      <label className="mb-6 block text-sm text-slate-300">
        Token de aprobación humana
        <input
          className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
          onChange={(event) => setToken(event.target.value)}
          type="password"
          value={token}
        />
      </label>

      {error && <p className="mb-4 text-sm text-red-300">{error}</p>}

      {proposals.length === 0 ? (
        <p className="text-sm text-slate-400">No hay propuestas de escalado.</p>
      ) : (
        <ul className="grid gap-3">
          {proposals.map((proposal) => (
            <li
              className="rounded-xl border border-slate-800 bg-slate-900 p-4"
              key={proposal.id}
            >
              <p className="font-medium text-slate-100">{proposal.target}</p>
              <p className="text-sm text-slate-300">
                {proposal.from_replicas} → {proposal.to_replicas} réplicas ·{" "}
                {STATUS_LABEL[proposal.status] ?? proposal.status}
              </p>
              {proposal.status === "PENDING_APPROVAL" && (
                <div className="mt-3 flex gap-2">
                  <button
                    className="rounded-lg bg-cyan-500 px-3 py-1.5 text-sm font-medium text-slate-950"
                    onClick={() => void approve(proposal)}
                    type="button"
                  >
                    Aprobar
                  </button>
                  <button
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200"
                    onClick={() => void reject(proposal)}
                    type="button"
                  >
                    Rechazar
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
