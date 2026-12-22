type Cell = string | number | null | undefined;

export function serializeCsv(rows: readonly (readonly Cell[])[]): string {
  return rows.map(row => row.map(cell => {
    let text = String(cell ?? '');
    if (typeof cell === 'string' && /^\s*[=+\-@\t\r]/u.test(text)) {
      text = "'" + text;
    }
    return '"' + text.replaceAll('"', '""') + '"';
  }).join(',')).join('\r\n') + '\r\n';
}

export function downloadCsv(filename: string, rows: readonly (readonly Cell[])[]) {
  const url = URL.createObjectURL(new Blob([serializeCsv(rows)], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
