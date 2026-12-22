import { NavLink } from 'react-router-dom';
import { X } from 'lucide-react';
import { NAVIGATION_CONFIG } from '../../config/navigation';

export default function Sidebar({ onClose }: { onClose?: () => void }) {
  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-y-auto px-3 py-4">
      <div className="flex items-center gap-3 border-b border-white/15 px-2 pb-4">
        <img alt="" className="h-8 w-8 shrink-0 rounded bg-primary object-contain" src={import.meta.env.BASE_URL + 'brand/compliancesahayak-logo.png'} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-bold">ComplianceSahayak</p>
          <p className="text-xs text-slate-300">Legal Metrology</p>
        </div>
        {onClose && <button autoFocus type="button" aria-label="Close navigation" className="rounded p-2 hover:bg-white/10" onClick={onClose}>
          <X size={20} aria-hidden="true" />
        </button>}
      </div>
      <nav aria-label="Primary navigation" className="mt-4 grid gap-1">
        {NAVIGATION_CONFIG.map(({ path, name, icon: Icon }) => (
          <NavLink key={path} to={path} end={path === '/app'} onClick={onClose}
            className={({ isActive }) => 'flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-semibold ' +
              (isActive ? 'bg-white text-primary' : 'text-slate-200 hover:bg-white/10 hover:text-white')}>
            <Icon size={19} className="shrink-0" aria-hidden="true" />
            {name}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
