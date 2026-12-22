import { LogOut, Menu } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';

export default function TopHeader({ onMenuToggle }: { onMenuToggle: () => void }) {
  const { logout, user } = useAuth();
  const navigate = useNavigate();
  return (
    <header className="sticky top-0 z-30 flex min-h-14 items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-2">
        <button type="button" aria-label="Toggle navigation" aria-controls="portal-navigation" aria-haspopup="dialog"
          className="portal-button lg:hidden" onClick={onMenuToggle}>
          <Menu size={20} aria-hidden="true" />
        </button>
        <span className="truncate text-sm font-semibold text-slate-900">
          {user?.role === 'ADMIN' ? 'Administration' : 'Officer Portal'}
        </span>
      </div>
      <div className="flex min-w-0 items-center gap-3">
        {user && <span className="hidden truncate text-sm text-slate-600 sm:inline" title={user.name}>{user.name}</span>}
        <button type="button" className="portal-button gap-2 whitespace-nowrap" onClick={() => {
          logout();
          navigate('/login');
        }}>
          <LogOut size={16} aria-hidden="true" /> Sign Out
        </button>
      </div>
    </header>
  );
}
