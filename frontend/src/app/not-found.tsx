import Link from "next/link";

export default function NotFound() {
  return (
    <main className="min-h-screen bg-[#0b0c0e] text-[#e6e8ec] flex items-center justify-center px-4">
      <div className="w-full max-w-md border border-[#23262c] bg-[#111317] p-8">
        <div className="mb-4 font-mono text-[11px] uppercase tracking-wider text-[#7d8590]">
          ERROR 404 / ROUTE NOT FOUND
        </div>
        <h1 className="text-lg font-semibold tracking-tight text-[#e6e8ec]">
          Qubit Route Unreachable
        </h1>
        <p className="mt-2 text-sm text-[#7d8590] leading-relaxed">
          The requested path does not exist inside the QRoute compiler workspace.
        </p>
        <div className="mt-6 pt-4 border-t border-[#23262c]">
          <Link
            href="/"
            className="inline-flex items-center justify-center rounded-[2px] border border-[#23262c] bg-[#0b0c0e] px-3.5 py-2 font-mono text-xs text-[#e6e8ec] hover:bg-[#181b20] hover:border-[#343944] transition-colors"
          >
            Return to QRoute Compiler
          </Link>
        </div>
      </div>
    </main>
  );
}
