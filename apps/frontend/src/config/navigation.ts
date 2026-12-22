import { 
  LayoutDashboard, 

  History, 
  BarChart3, 
  Map as MapIcon,
  ShieldCheck
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';


export interface NavItem {
  name: string;
  path: string;
  icon: LucideIcon;

}

export const NAVIGATION_CONFIG: NavItem[] = [
// Officer Routes
  { name: 'Dashboard', path: '/app', icon: LayoutDashboard },
  { name: 'New Inspection', path: '/app/inspection/new', icon: ShieldCheck },
  { name: 'Inspection Dossiers', path: '/app/history', icon: History },
  { name: 'Analytics', path: '/app/analytics', icon: BarChart3 },
  { name: 'Map View', path: '/app/map', icon: MapIcon },
];
