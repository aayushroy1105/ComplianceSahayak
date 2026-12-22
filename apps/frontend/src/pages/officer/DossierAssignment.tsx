import { useRef, useState, type FormEvent } from 'react';
import { ApiClient } from '../../api/client';

export default function DossierAssignment({ id, officerId, locked, onUpdated }: {
  id: string;
  officerId: string | null;
  locked: boolean;
  onUpdated: () => Promise<void>;
}) {
  const pending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked || pending.current) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const officer = String(data.get('officer') ?? '').trim();
    const reason = String(data.get('reason') ?? '').trim();
    if (!officer || officer === officerId || !reason) {
      setMessage('');
      setError('Enter a different officer profile ID and a reason.');
      return;
    }

    pending.current = true;
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await ApiClient.post('/inspections/' + encodeURIComponent(id) + '/reassign', { officer_id: officer, reason });
      form.reset();
      setMessage('Assignment updated.');
      await onUpdated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Assignment could not be updated.');
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <section className="portal-card min-w-0 space-y-3 p-4 sm:p-5" aria-labelledby="assignment-title">
    <h2 id="assignment-title" className="text-lg font-semibold">Officer assignment</h2>
    <p className="break-all text-sm text-slate-700">Current officer profile ID {officerId ?? 'Unassigned'}</p>
    {locked ? <p className="text-sm text-slate-600">Locked dossiers cannot be reassigned.</p> :
      <form onSubmit={submit} className="grid gap-3">
        <p className="text-sm text-slate-600">Use the profile ID of an active officer. The reason is recorded in the audit trail.</p>
        <label className="grid gap-1 text-sm font-medium">Officer profile ID
          <input name="officer" required maxLength={36} className="portal-control w-full" disabled={busy} />
        </label>
        <label className="grid gap-1 text-sm font-medium">Assignment reason
          <textarea name="reason" required maxLength={5000} rows={2} className="portal-control w-full" disabled={busy} />
        </label>
        <button type="submit" disabled={busy} className="portal-button portal-button-primary justify-self-start">
          {busy ? 'Updating assignment…' : officerId ? 'Reassign dossier' : 'Assign dossier'}
        </button>
      </form>}
    {error && <p role="alert" className="text-sm text-rose-800">{error}</p>}
    {message && <p role="status" className="text-sm text-emerald-800">{message}</p>}
  </section>;
}
