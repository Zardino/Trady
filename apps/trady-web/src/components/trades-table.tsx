import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { recentTrades } from "@/lib/mock-data";
import { formatCurrency } from "@/lib/utils";

export function TradesTable() {
  return (
    <Card className="overflow-hidden border-white/[0.08] bg-[#07111c]/82">
      <CardHeader className="border-b border-white/[0.07] p-4">
        <CardTitle>Recent Trades</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto p-0">
        <Table>
          <TableHeader>
            <TableRow className="border-white/[0.07] hover:bg-transparent">
              <TableHead>Time</TableHead>
              <TableHead>Symbol</TableHead>
              <TableHead>Portfolio</TableHead>
              <TableHead>Side</TableHead>
              <TableHead>Entry</TableHead>
              <TableHead>Exit</TableHead>
              <TableHead>P&L</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {recentTrades.map((trade) => (
              <TableRow key={`${trade.date}-${trade.ticker}-${trade.portfolio}`} className="border-white/[0.06]">
                <TableCell className="whitespace-nowrap font-mono text-xs text-slate-500">{trade.date}</TableCell>
                <TableCell className="font-semibold text-slate-100">{trade.ticker}</TableCell>
                <TableCell className="max-w-[160px] truncate text-slate-400">{trade.portfolio}</TableCell>
                <TableCell>
                  <Badge tone={trade.action === "BUY" ? "success" : "warning"} className="h-6">
                    {trade.action === "BUY" ? "Long" : "Short"}
                  </Badge>
                </TableCell>
                <TableCell>{trade.entry.toFixed(2)}</TableCell>
                <TableCell>{trade.exit?.toFixed(2) ?? "-"}</TableCell>
                <TableCell className={trade.pnl >= 0 ? "font-semibold text-emerald-400" : "font-semibold text-rose-400"}>
                  {trade.pnl === 0 ? "-" : formatCurrency(trade.pnl)}
                </TableCell>
                <TableCell>
                  <Badge tone={trade.status === "Closed" ? "success" : trade.status === "Open" ? "default" : "warning"} className="h-6">
                    {trade.status}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <button className="h-12 w-full border-t border-white/[0.07] text-xs font-medium text-slate-400 transition hover:bg-white/[0.03] hover:text-slate-100">
          View All Trades
        </button>
      </CardContent>
    </Card>
  );
}