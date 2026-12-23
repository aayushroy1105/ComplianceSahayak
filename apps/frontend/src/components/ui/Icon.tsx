import {
  AlertCircle, ArrowRight, Calendar, CalendarDays, Camera, CheckCircle2, ChevronRight,
  Circle, Contrast, Download, Eye, EyeOff, FilePenLine, Focus,
  Gavel, Hourglass, ImageOff, Info, Layers, Mail, Plus,
  RefreshCw, RotateCcw, ScanText, Search, ShieldCheck, Tag, Tags,
  Unlock, ZoomIn, ZoomOut,
  type LucideIcon,
} from 'lucide-react';

interface IconProps {
  name: string;
  className?: string;
}

const iconMap: Record<string, LucideIcon> = {
  error: AlertCircle,
  visibility: Eye,
  visibility_off: EyeOff,
  gavel: Gavel,
  arrow_forward: ArrowRight,
  search: Search,
  calendar_today: Calendar,
  restart_alt: RotateCcw,
  add_a_photo: Camera,
  photo_camera_back: Camera,
  verified: CheckCircle2,
  refresh: RefreshCw,
  download: Download,
  add: Plus,
  center_focus_strong: Focus,
  info: Info,
  zoom_in: ZoomIn,
  zoom_out: ZoomOut,
  verified_user: ShieldCheck,
  alternate_email: Mail,
  lock_open: Unlock,
  chevron_right: ChevronRight,
  tag: Tag,
  event: CalendarDays,
  layers: Layers,
  contrast: Contrast,
  image_not_supported: ImageOff,
  hourglass_empty: Hourglass,
  psychology: ScanText,
  category: Tags,
  edit_note: FilePenLine,
};

export default function Icon({ name, className }: IconProps) {
  const Glyph = iconMap[name.trim()] || Circle;
  return <Glyph aria-hidden="true" className={className} />;
}
