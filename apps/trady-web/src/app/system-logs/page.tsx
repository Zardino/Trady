"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, RefreshCw } from "lucide-react";
import { errorResource, fetchResource } from "@/lib/api/resources";
import type { ResourceResponse, SystemLog } from "@/lib/types";

export default function SystemLogsPage() {
  const [logs, setLogs] = useState<ResourceResponse<SystemLog[]> | null>(null);

  const loadLogs = () => {
    const controller = new AbortController();
    fetchResource<ResourceResponse<SystemLog[]>>("/dashboard/system-logs?limit=120", controller.signal)
      .then(setLogs)
      .catch((error) => {
        if ((error as Error).name !== "AbortError") setLogs(errorResource<SystemLog[]>([], "System logs unavailable"));
      });
    return () => controller.abort();
  };

  useEffect(() => loadLogs(), []);

  return (
    <main className="premium-page">
      <header className="premium-page-header">
        <Link href="/"><ChevronLeft size={18} /> Dashboard</Link>
        <div>
          <span>Trady</span>
          <h1>System Logs</h1>
        </div>
        <button type="button" onClick={loadLogs}><RefreshCw size={16} /> Refresh</button>
      </header>
      <section className="logs-panel">
        {logs?.status === "ready" ? logs.data.map((log, index) => (
          <article key={`${log.service}-${index}`} className={`log-row log-row--${log.level}`}>
            <span>{log.service}</span>
            <b>{log.level}</b>
            <p>{log.message}</p>
          </article>
        )) : <p className="table-state">{logs?.message || "Loading sanitized logs..."}</p>}
      </section>
    </main>
  );
}
