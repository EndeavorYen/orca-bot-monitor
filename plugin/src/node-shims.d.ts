// Only the Node APIs the worker uses, so `tsc -p .` type-checks without node_modules/@types/node.
declare module 'node:child_process' {
  export function execFile(
    file: string,
    args: readonly string[],
    options: { cwd?: string; timeout?: number; windowsHide?: boolean; encoding?: 'utf8'; maxBuffer?: number },
    callback: (error: (Error & { code?: unknown }) | null, stdout: string, stderr: string) => void
  ): unknown
}

declare module 'node:url' {
  export function fileURLToPath(url: string | URL): string
}

declare module 'node:fs' {
  export function existsSync(path: string): boolean
}

declare module 'node:path' {
  export function join(...parts: string[]): string
}
