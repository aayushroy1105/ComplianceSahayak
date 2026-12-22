import { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import AppLayout from './components/layout/AppLayout';
import ProtectedRoute from './components/layout/ProtectedRoute';
import { AuthProvider } from './contexts/AuthProvider';

// Auth
import LoginPage from './pages/auth/LoginPage';

// Officer Pages
import OfficerDashboard from './pages/officer/OfficerDashboard';
import NewInspection from './pages/officer/NewInspection';
import InspectionDetail from './pages/officer/InspectionDetail';
import OfficerHistory from './pages/officer/OfficerHistory';
import Analytics from './pages/officer/Analytics';

const MapPage = lazy(() => import('./pages/officer/Map'));

function App() {
  return (
    <AuthProvider>
      <Router>
        <Routes>
        <Route path="/login" element={<LoginPage />} />
        
        <Route path="/" element={<Navigate to="/login" replace />} />

        {/* Officer Routes (/app) */}
        <Route element={<ProtectedRoute allowedRoles={['OFFICER', 'ADMIN']} />}>
          <Route path="/app" element={<AppLayout />}>
            <Route index element={<OfficerDashboard />} />
            <Route path="inspection/new" element={<NewInspection />} />
            <Route path="inspection/:id" element={<InspectionDetail />} />
            <Route path="history" element={<OfficerHistory />} />
            <Route path="analytics" element={<Analytics />} />
            <Route path="map" element={<Suspense fallback={<p role="status">Loading map…</p>}><MapPage /></Suspense>} />
          </Route>
        </Route>
      </Routes>
    </Router>
    </AuthProvider>
  );
}

export default App;
