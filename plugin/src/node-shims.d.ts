// Only the Node APIs the plugin uses, so `tsc -p .` type-checks without node_modules/@types/node.
declare module 'node:child_process' {
  export function execFile(
    file: string,
    args: readonly string[],
    options: { cwd?: string; timeout?: number; windowsHide?: boolean; encoding?: 'utf8'; maxBuffer?: number; detached?: boolean },
    callback: (error: (Error & { code?: unknown; killed?: boolean }) | null, stdout: string, stderr: string) => void
  ): { pid?: number }
}

declare module 'node:url' {
  export function fileURLToPath(url: string | URL): string
}

declare module 'node:fs' {
  export function existsSync(path: string): boolean
  export function mkdtempSync(prefix: string): string
  export function writeFileSync(path: string, data: string): void
  export function readFileSync(path: string, encoding: 'utf8'): string
}

declare module 'node:path' {
  export function join(...parts: string[]): string
}

declare module 'node:os' {
  export function tmpdir(): string
}

declare const process: {
  platform: string
  execPath: string
  kill(pid: number, signal?: string | number): boolean
}
