"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";

type Release = {
  id: string;
  slug: string;
  version: number;
  template: string;
  status: string;
  manifest_hash: string;
  error_code: string | null;
  manifest: Manifest | null;
};

type Manifest = {
  host: string;
  image: string;
  internal_port: number;
  resources: { memory_mb: number; cpus: number; pids: number; tmpfs_mb: number };
  volumes: { name: string; mount_path: string }[];
  env: Record<string, string>;
  source_hash: string;
};

const STATUS_LABEL: Record<string, string> = {
  PENDING_APPROVAL: "Pendiente de aprobación",
  DEPLOYING: "Desplegando…",
  LIVE: "En línea",
  FAILED: "Falló",
  SUPERSEDED: "Reemplazada",
  ROLLED_BACK: "Revertida",
};

async function errorText(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : `Error ${response.status}`;
  } catch {
    return `Error ${response.status}`;
  }
}

export default function AppsPage() {
  const [releases, setReleases] = useState<Release[]>([]);
  const [details, setDetails] = useState<Record<string, Manifest>>({});
  const [slug, setSlug] = useState("");
  const [title, setTitle] = useState("");
  const [plainHttp, setPlainHttp] = useState(true);
  // El token de aprobación solo vive en memoria: no se guarda en el navegador.
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const response = await fetch("/api/apps");
    if (response.ok) setReleases((await response.json()) as Release[]);
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const deploying = releases.some((release) => release.status === "DEPLOYING");
  useEffect(() => {
    if (!deploying) return;
    const timer = window.setInterval(() => void refresh(), 3000);
    return () => window.clearInterval(timer);
  }, [deploying, refresh]);

  async function propose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    const params: Record<string, string> = {
      cookie_secure: plainHttp ? "false" : "true",
    };
    if (title.trim()) params.app_title = title.trim();
    try {
      const response = await fetch("/api/apps", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ template: "web-login", slug, params }),
      });
      if (!response.ok) throw new Error(await errorText(response));
      const release = (await response.json()) as Release;
      if (release.manifest) {
        setDetails((current) => ({ ...current, [release.id]: release.manifest! }));
      }
      await refresh();
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : "No se pudo proponer la app.");
    } finally {
      setBusy(false);
    }
  }

  async function show(release: Release) {
    const response = await fetch(`/api/apps/releases/${release.id}`);
    if (!response.ok) return;
    const full = (await response.json()) as Release;
    if (full.manifest) {
      setDetails((current) => ({ ...current, [release.id]: full.manifest! }));
    }
  }

  async function approve(release: Release) {
    setError(null);
    const response = await fetch(`/api/apps/releases/${release.id}/approve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-EOS-Approval-Token": token,
      },
      // Se aprueba el hash que se está viendo; si el manifiesto cambió, el
      // servidor responde 409 y no despliega nada.
      body: JSON.stringify({ manifest_hash: release.manifest_hash }),
    });
    if (!response.ok) setError(await errorText(response));
    await refresh();
  }

  async function rollback(slugToRevert: string) {
    setError(null);
    const response = await fetch(`/api/apps/${slugToRevert}/rollback`, {
      method: "POST",
      headers: { "X-EOS-Approval-Token": token },
    });
    if (!response.ok) setError(await errorText(response));
    await refresh();
  }

  const liveSlugs = new Set(
    releases.filter((r) => r.status === "LIVE").map((r) => r.slug),
  );
  const canRollback = (release: Release) =>
    release.status === "LIVE" &&
    releases.some(
      (other) =>
        other.slug === release.slug &&
        other.status === "SUPERSEDED" &&
        other.version < release.version,
    );

  return (
    <main className="mx-auto w-full max-w-4xl px-4 py-8">
      <header className="mb-6 flex items-center justify-between border-b border-slate-800 pb-5">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.25em] text-cyan-400">
            EOS SKINFACTORY
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-white">Apps generadas</h1>
        </div>
        <Link className="text-sm text-slate-300 hover:text-white" href="/">
          ← Chat
        </Link>
      </header>

      <form
        className="mb-6 grid gap-3 rounded-xl border border-slate-800 bg-slate-900 p-4"
        onSubmit={propose}
      >
        <h2 className="font-medium text-slate-100">Proponer app «web con login»</h2>
        <label className="text-sm text-slate-300">
          Nombre (slug)
          <input
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
            onChange={(event) => setSlug(event.target.value)}
            pattern="[a-z][a-z0-9-]{1,38}[a-z0-9]"
            required
            value={slug}
          />
        </label>
        <label className="text-sm text-slate-300">
          Título (opcional)
          <input
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white"
            maxLength={60}
            onChange={(event) => setTitle(event.target.value)}
            value={title}
          />
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-300">
          <input
            checked={plainHttp}
            onChange={(event) => setPlainHttp(event.target.checked)}
            type="checkbox"
          />
          Servir por HTTP local sin TLS (la cookie de sesión no será «Secure»)
        </label>
        <button
          className="justify-self-start rounded-lg bg-cyan-600 px-4 py-2 font-medium text-white disabled:opacity-50"
          disabled={busy || slug.length < 3}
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

      <section aria-label="Releases" className="space-y-4">
        {releases.length === 0 && (
          <p className="text-sm text-slate-400">Todavía no hay apps.</p>
        )}
        {releases.map((release) => {
          const manifest = details[release.id];
          return (
            <article
              className="rounded-xl border border-slate-800 bg-slate-900 p-4"
              key={release.id}
            >
              <div className="flex items-center justify-between gap-3">
                <h3 className="font-medium text-white">
                  {release.slug} · v{release.version}
                </h3>
                <span className="text-sm text-slate-300">
                  {STATUS_LABEL[release.status] ?? release.status}
                </span>
              </div>
              <p className="mt-1 break-all font-mono text-xs text-slate-500">
                {release.manifest_hash}
              </p>
              {release.error_code && (
                <p className="mt-2 text-sm text-red-300">
                  Código de error: {release.error_code}
                </p>
              )}
              {release.status === "LIVE" && manifest && (
                <p className="mt-2 text-sm text-slate-300">
                  http://{manifest.host}:8080/
                </p>
              )}
              {manifest ? (
                <dl className="mt-3 grid grid-cols-[8rem_1fr] gap-1 text-sm text-slate-300">
                  <dt>Host</dt>
                  <dd>{manifest.host}</dd>
                  <dt>Imagen</dt>
                  <dd className="font-mono">{manifest.image}</dd>
                  <dt>Recursos</dt>
                  <dd>
                    {manifest.resources.memory_mb} MB · {manifest.resources.cpus} CPU
                    · {manifest.resources.pids} PIDs
                  </dd>
                  <dt>Datos</dt>
                  <dd>
                    {manifest.volumes
                      .map((volume) => `${volume.name} → ${volume.mount_path}`)
                      .join(", ")}
                  </dd>
                  <dt>Entorno</dt>
                  <dd className="font-mono">
                    {Object.entries(manifest.env)
                      .map(([key, value]) => `${key}=${value}`)
                      .join(" ")}
                  </dd>
                  <dt>Código</dt>
                  <dd className="break-all font-mono text-xs">{manifest.source_hash}</dd>
                </dl>
              ) : (
                <button
                  className="mt-3 text-sm text-cyan-400 hover:text-cyan-300"
                  onClick={() => void show(release)}
                  type="button"
                >
                  Ver manifiesto
                </button>
              )}
              <div className="mt-3 flex gap-3">
                {release.status === "PENDING_APPROVAL" && (
                  <button
                    className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                    disabled={!token || !manifest}
                    onClick={() => void approve(release)}
                    type="button"
                  >
                    Aprobar este manifiesto
                  </button>
                )}
                {canRollback(release) && liveSlugs.has(release.slug) && (
                  <button
                    className="rounded-lg border border-amber-600 px-4 py-2 text-sm text-amber-200 disabled:opacity-50"
                    disabled={!token}
                    onClick={() => void rollback(release.slug)}
                    type="button"
                  >
                    Volver a la release anterior
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </section>
    </main>
  );
}
