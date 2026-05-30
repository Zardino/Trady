import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { liveLogs } from "@/lib/mock-data";

export function LiveLogs() {
  return (
    <Card className="overflow-hidden border-white/[0.08] bg-[#07111c]/82">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <CardTitle>Live Logs</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 p-4">
        {liveLogs.map((log) => (
          <div key={`${log.timestamp}-${log.message}`} className="rounded-md border border-white/[0.07] bg-white/[0.025] p-3">
            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-xs text-slate-500">{log.timestamp}</span>
              <Badge tone={log.level === "INFO" ? "success" : log.level === "WARN" ? "warning" : "danger"} className="h-6">
                {log.level}
              </Badge>
            </div>
            <p className="mt-2 text-sm leading-5 text-slate-300">{log.message}</p>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}