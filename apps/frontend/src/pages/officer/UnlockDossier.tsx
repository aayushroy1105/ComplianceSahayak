import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiClient } from '../../api/client';

export default function UnlockDossier() {
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  return <details className="portal-card p-4 sm:p-5">
    <summary className="cursor-pointer rounded font-semibold focus-visible:outline-2 focus-visible:outline-offset-4">
      Unlock a dossier
    </summary>
    <div className="mt-3 max-w-2xl space-y-3">
      <p className="text-sm text-slate-700">Unlock a locked dossier assigned to you to resume permitted inspection work.</p>
      <p className="text-sm text-slate-600">The action takes effect immediately for eligible dossiers. Assignment and access stay the same.</p>
      <form className="grid gap-3" aria-busy={busy} onSubmit={async event => {
        event.preventDefault();
        if (submitting.current) return;
        setMessage('');
        setError('');
        const data = new FormData(event.currentTarget);
        const identifier = String(data.get('identifier') ?? '').trim();
        const reason = String(data.get('reason') ?? '').trim();
        if (!identifier || !reason) {
          setError(!identifier ? 'Enter an inspection code or UUID.' : 'Reason required');
          return;
        }
        submitting.current = true;
        setBusy(true);
        try {
          await ApiClient.post('/inspections/unlock', { identifier, reason });
          setMessage('Unlock action processed. Check your dossier for its current lock status.');
        } catch (error) {
          setError(error instanceof Error ? error.message : 'Unlock failed.');
        } finally {
          submitting.current = false;
          setBusy(false);
        }
      }}>
        <label className="grid gap-1 text-sm font-medium">Inspection identifier
          <input required maxLength={80} name="identifier" className="portal-control w-full"
            aria-describedby="unlock-identifier-help" />
        </label>
        <p id="unlock-identifier-help" className="text-xs text-slate-600">
          Use the exact inspection code shown in <Link className="underline" to="/app/history">Inspection Dossiers</Link> or the full UUID from the dossier URL.
        </p>
        <label className="grid gap-1 text-sm font-medium">Reason
          <textarea required maxLength={5000} name="reason" rows={2} className="portal-control w-full"
            aria-describedby="unlock-reason-help" />
        </label>
        <p id="unlock-reason-help" className="text-xs text-slate-600">Explain why work needs to resume. A successful unlock records the reason in the audit timeline.</p>
        <button type="submit" disabled={busy} className="portal-button portal-button-primary justify-self-start">
          {busy ? 'Processing…' : 'Unlock dossier'}
        </button>
      </form>
      {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
      {message && <p role="status" className="rounded-lg bg-slate-50 p-3 text-sm text-slate-800">{message}</p>}
    </div>
  </details>;
}
