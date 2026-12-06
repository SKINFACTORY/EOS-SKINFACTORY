"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";

type Job = {
  id: string;
  job_id: string;
  kind: string;
  status: string;
  job_hash: string;
  detail: string | null;
};

const KINDS = ["llm_batch", "embed_documents", "benchmark"] as const;

const STATUS_LABEL: Record<string, string> = {
  PENDING_APPROVAL: "Pendiente de aprobación",
  QUEUED: "En cola",
  RUNNING: "En ejecución",
  SUCCEEDED: "Completado",
  FAILED: "Falló",
  CANCELLED: "Cancelado",
};

const ACTIVE = new Set(["QUEUED", "RUNNING"]);

async function errorText(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : `Error ${response.status}`;
  } catch {
    return `Error ${response.status}`;
  }
}

const inputClass =
  "mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white";

export default function ClusterPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [jobId, setJobId] = useState("");
  const [kind, setKind] = useState<string>(KINDS[0]);
  const [inputPath, setInputPath] = useState("");
  const [outputPath, setOutputPath] = useState("");
  const [cpus, setCpus] = useState(4);
  const [memoryGb, setMemoryGb] = useState(16);
  const [gpus, setGpus] = useState(0);
  const [walltime, setWalltime] = useState(60);
  // El token de aprobación solo vive en memoria: no se guarda en el navegador.
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const response = await fetch("/api/cluster/jobs");
    if (response.ok) setJobs((await response.json()) as Job[]);
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Mientras haya trabajos activos se consulta `sync`, que actualiza el estado
  // desde el backend y lo devuelve.
  const active = jobs.filter((job) => ACTIVE.has(job.status));
  const activeKey = active.map((job) => job.job_id).join(",");
  useEffect(() => {
    if (!activeKey) return;
    const ids = activeKey.split(",");
    const timer = window.setInterval(() => {
      void Promise.all(
        ids.map((id) => fetch(`/api/cluster/jobs/${id}/sync`, { method: "POST" })),
      ).then(() => refresh());
    }, 3000);
    return () => window.clearInterval(timer);
  }, [activeKey, refresh]);

  async function propose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const response = await fetch("/api/cluster/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_id: jobId,
          kind,
          input_path: inputPath,
          output_path: outputPath,
          resources: { cpus, memory_gb: memoryGb, gpus, walltime_min: walltime },
        }),
      });
      if (!response.ok) throw new Error(await errorText(response));
      await refresh();
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : "No se pudo proponer el trabajo.");
    } finally {
      setBusy(false);
    }
  }

  async function approve(job: Job) {
    setError(null);
    const response = await fetch(`/api/cluster/jobs/${job.job_id}/approve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-EOS-Approval-Token": token,
      },
      // Se aprueba el hash que se está viendo; si el trabajo cambió, el
      // servidor responde 409 y no lo envía al clúster.
      body: JSON.stringify({ job_hash: job.job_hash }),
    });
    if (!response.ok) setError(await errorText(response));
    await refresh();
  }

  async function cancel(job: Job) {
    setError(null);
    const response = await fetch(`/api/cluster/jobs/${job.job_id}/cancel`, {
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
          <h1 className="mt-1 text-2xl font-semibold text-white">Trabajos de clúster</h1>
        </div>
        <Link className="text-sm text-slate-300 hover:text-white" href="/">
          ← Chat
        </Link>
      </header>

      <p className="mb-4 rounded-lg border border-amber-900 bg-amber-950/40 p-3 text-sm text-amber-200">
        Fase 4 en modo simulado: todavía no hay un clúster real conectado, los
        trabajos se ejecutan en un simulador.
      </p>

      <form
        className="mb-6 grid gap-3 rounded-xl border border-slate-800 bg-slate-900 p-4"
        onSubmit={propose}
      >
        <h2 className="font-medium text-slate-100">Proponer trabajo</h2>
        <label className="text-sm text-slate-300">
          Identificador
          <input
            className={inputClass}
            onChange={(event) => setJobId(event.target.value)}
            required
            value={jobId}
          />
        </label>
        <label className="text-sm text-slate-300">
          Tipo
          <select
            className={inputClass}
            onChange={(event) => setKind(event.target.value)}
            value={kind}
          >
            {KINDS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm text-slate-300">
            Ruta de entrada (relativa)
            <input
              className={inputClass}
              onChange={(event) => setInputPath(event.target.value)}
              required
              value={inputPath}
            />
          </label>
          <label className="text-sm text-slate-300">
            Ruta de salida (relativa)
            <input
              className={inputClass}
              onChange={(event) => setOutputPath(event.target.value)}
              required
              value={outputPath}
            />
          </label>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <label className="text-sm text-slate-300">
            CPUs (≤64)
            <input
              className={inputClass}
              max={64}
              min={1}
              onChange={(event) => setCpus(Number(event.target.value))}
              type="number"
              value={cpus}
            />
          </label>
          <label className="text-sm text-slate-300">
            Memoria GB (≤512)
            <input
              className={inputClass}
              max={512}
              min={1}
              onChange={(event) => setMemoryGb(Number(event.target.value))}
              type="number"
              value={memoryGb}
            />
          </label>
          <label className="text-sm text-slate-300">
            GPUs (≤8)
            <input
              className={inputClass}
              max={8}
              min={0}
              onChange={(event) => setGpus(Number(event.target.value))}
              type="number"
              value={gpus}
            />
          </label>
          <label className="text-sm text-slate-300">
            Minutos (≤1440)
            <input
              className={inputClass}
              max={1440}
              min={1}
              onChange={(event) => setWalltime(Number(event.target.value))}
              type="number"
              value={walltime}
            />
          </label>
        </div>
        <button
          className="justify-self-start rounded-lg bg-cyan-600 px-4 py-2 font-medium text-white disabled:opacity-50"
          disabled={busy || !jobId || !inputPath || !outputPath}
          type="submit"
        >
          Proponer
        </button>
      </form>

      <label className="mb-4 block text-sm text-slate-300">
        Token de aprobación humana (no se guarda)
        <input
          autoComplete="off"
          className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white"
          onChange={(event) => setToken(event.target.value)}
          type="password"
          value={token}
        />
      </label>

      {error && (
        <p className="mb-4 rounded-lg border border-red-900 bg-red-950/50 p-3 text-sm text-red-200">
          {error}
        </p>
      )}

      <section aria-label="Trabajos" className="space-y-4">
        {jobs.length === 0 && (
          <p className="text-sm text-slate-400">Todavía no hay trabajos.</p>
        )}
        {jobs.map((job) => (
          <article
            className="rounded-xl border border-slate-800 bg-slate-900 p-4"
            key={job.id}
          >
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-medium text-white">
                {job.job_id} · {job.kind}
              </h3>
              <span className="text-sm text-slate-300">
                {STATUS_LABEL[job.status] ?? job.status}
              </span>
            </div>
            <p className="mt-1 break-all font-mono text-xs text-slate-500">
              {job.job_hash}
            </p>
            {job.detail && <p className="mt-2 text-sm text-red-300">{job.detail}</p>}
            <div className="mt-3 flex gap-3">
              {job.status === "PENDING_APPROVAL" && (
                <button
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                  disabled={!token}
                  onClick={() => void approve(job)}
                  type="button"
                >
                  Aprobar este trabajo
                </button>
              )}
              {(job.status === "PENDING_APPROVAL" || ACTIVE.has(job.status)) && (
                <button
                  className="rounded-lg border border-amber-600 px-4 py-2 text-sm text-amber-200 disabled:opacity-50"
                  disabled={!token}
                  onClick={() => void cancel(job)}
                  type="button"
                >
                  Cancelar
                </button>
              )}
            </div>
          </article>
        ))}
      </section>
    </main>
  );
}
