import { useEffect, useRef } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import TopHeader from './TopHeader';

export default function AppLayout() {
  const menu = useRef<HTMLDialogElement>(null);
  const main = useRef<HTMLElement>(null);
  const { pathname } = useLocation();

  useEffect(() => {
    menu.current?.close();
    main.current?.focus({ preventScroll: true });
  }, [pathname]);

  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 64rem)');
    const closeMobileMenu = () => { if (desktop.matches) menu.current?.close(); };
    desktop.addEventListener('change', closeMobileMenu);
    return () => desktop.removeEventListener('change', closeMobileMenu);
  }, []);

  return (
    <div className="min-h-screen bg-background text-on-background antialiased">
      <a href="#portal-main" className="skip-link">Skip to content</a>
      <aside className="hidden lg:flex fixed inset-y-0 left-0 z-40 w-[248px] bg-primary text-white">
        <Sidebar />
      </aside>
      <dialog ref={menu} id="portal-navigation" aria-label="Navigation menu" className="portal-drawer lg:hidden"
        onKeyDown={event => {
          if (event.key !== 'Tab') return;
          const items = event.currentTarget.querySelectorAll<HTMLElement>('button, a[href]');
          const first = items[0];
          const last = items[items.length - 1];
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last?.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first?.focus();
          }
        }}>
        <Sidebar onClose={() => menu.current?.close()} />
      </dialog>
      <div className="min-w-0 lg:pl-[248px]">
        <TopHeader onMenuToggle={() => menu.current?.showModal()} />
        <main id="portal-main" ref={main} tabIndex={-1} className="mx-auto flex w-full max-w-7xl min-w-0 flex-col gap-6 px-4 py-5 sm:px-6 sm:py-7 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
