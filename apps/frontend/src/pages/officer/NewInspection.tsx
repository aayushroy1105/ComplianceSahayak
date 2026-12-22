import React, { useState, useRef, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import Icon from '../../components/ui/Icon';
import { inspectionsApi } from '../../api/inspections';
import type { ApiError } from '../../api/types';

type AngleType = 'FRONT' | 'BACK' | 'SIDE' | 'OTHER';
interface UploadedAngle {
  file: File;
  previewUrl: string;
  type: AngleType;
  id: string;
}

const NewInspection: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const administrativeIntake = user?.role === 'ADMIN';
  const fileInputRef = useRef<HTMLInputElement>(null);
  
  const pendingAngleRef = useRef<AngleType>('FRONT');
  const [angles, setAngles] = useState<UploadedAngle[]>([]);
  const [uploadedAngleIds, setUploadedAngleIds] = useState<Set<string>>(new Set());
  
  const [latitude, setLatitude] = useState<number | null>(null);
  const [longitude, setLongitude] = useState<number | null>(null);
  const [locationText, setLocationText] = useState('retail');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (position) => {
          setLatitude(position.coords.latitude);
          setLongitude(position.coords.longitude);
        },
        (error) => {
          console.warn("Geolocation access denied or unavailable:", error);
        }
      );
    }
  }, []);

  const initiateUpload = (type: AngleType) => {
    if (isSubmitting) return;
    pendingAngleRef.current = type;
    fileInputRef.current?.click();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || isSubmitting) return;
    e.target.value = '';

    // Validate size (5MB)
    if (file.size > 5 * 1024 * 1024) {
      setErrorMsg('Image exceeds 5MB limit.');
      return;
    }
    // Validate type
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setErrorMsg('Only JPEG, PNG, and WebP are allowed.');
      return;
    }

    setErrorMsg(null);
    const newAngle: UploadedAngle = {
      file,
      previewUrl: URL.createObjectURL(file),
      type: pendingAngleRef.current,
      id: crypto.randomUUID()
    };
    
    setAngles(prev => [...prev, newAngle]);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const [intakeId, setIntakeId] = useState('');
  const handleStartExtraction = async () => {
    if (isSubmitting) return;
    if (!administrativeIntake && angles.length === 0 && uploadedAngleIds.size === 0) {
      setErrorMsg('Please select at least one package image file before submitting intake.');
      return;
    }

    setErrorMsg(null);
    setIsSubmitting(true);
    let currentInspectionId = intakeId;

    try {
      // 1. Create Inspection
      if (!currentInspectionId) {
        const createRes = await inspectionsApi.createInspection({
          location_text: locationText || undefined,
          inspection_date: new Date().toISOString(),
          ...(latitude !== null && longitude !== null ? { latitude, longitude } : {})
        });
        currentInspectionId = createRes.id;
        setIntakeId(createRes.id);
      }

      if (administrativeIntake) {
        navigate(`/app/inspection/${currentInspectionId}`);
        return;
      }

      // 2. Upload Images
      for (const angle of angles) {
        if (!uploadedAngleIds.has(angle.id)) {
          await inspectionsApi.uploadImage(currentInspectionId, angle.file, angle.type);
          setUploadedAngleIds(prev => new Set(prev).add(angle.id));
        }
      }

      // 3. Extract declarations from the uploaded images
      await inspectionsApi.analyze(currentInspectionId);

      // Success, go to Dossier
      navigate(`/app/inspection/${currentInspectionId}`);
    } catch (error) {
      const apiError = error as ApiError;
      setErrorMsg(`Failed: ${apiError.detail || apiError.message || 'Unknown error'}`);
      // If we failed after creation, we don't navigate, but we show the error.
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col w-full pb-8 space-y-6">
      <div className="space-y-3">
        <nav aria-label="Breadcrumb" className="text-sm text-slate-600">
          <Link className="hover:underline" to="/app">Dashboard</Link>
          <span aria-hidden="true"> / </span><span aria-current="page">New inspection</span>
        </nav>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">New inspection</h1>
          <p className="mt-1 text-sm text-slate-600">{administrativeIntake ? 'Create a dossier, then assign an officer to collect and review the evidence.' : 'Add package photographs and location details before extracting declarations.'}</p>
        </div>
        {errorMsg && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{errorMsg}</p>}
      </div>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Left Column: Image Capture */}
        {!administrativeIntake && <div className="xl:col-span-7 flex flex-col space-y-6">
          <div className="bg-white p-5 sm:p-6 rounded-xl shadow-sm border border-slate-200 flex flex-col space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
              <div>
                <div className="flex items-center gap-2">
                  <Icon name="photo_camera_back" className="text-slate-900 text-[20px]" />
                  <h2 className="font-bold text-base text-slate-900">Package photographs</h2>
                </div>
                <p className="text-xs text-slate-500 mt-0.5">Photograph each printed panel straight on, in even light without glare.</p>
              </div>
            </div>

            <input 
              type="file" 
              ref={fileInputRef} 
              className="hidden" 
              accept="image/jpeg, image/png, image/webp"
              onChange={handleFileChange} 
            />
            
            {angles.length === 0 ? (
              <div className="group relative w-full rounded-xl bg-slate-50 border-2 border-dashed border-slate-200 p-6 sm:p-8 flex flex-col items-center justify-center text-center shadow-inner">
                <div className="w-14 h-14 rounded-full bg-white shadow-sm border border-slate-100 flex items-center justify-center text-slate-500 mb-3">
                  <Icon name="add_a_photo" className="text-[30px]" />
                </div>
                <span className="text-sm font-bold text-slate-900 mb-1">Upload Packaging Images</span>
                <p className="text-xs text-slate-500 max-w-md mb-4 leading-relaxed">Select the panel for each JPEG, PNG or WebP photograph. Maximum 5 MB per image.</p>
                <div className="flex flex-wrap items-center justify-center gap-3">
                  {(['FRONT', 'BACK', 'SIDE', 'OTHER'] as AngleType[]).map(type => (
                    <button 
                      key={type}
                      type="button"
                      className="px-4 py-2 rounded-lg bg-slate-900 text-white text-xs font-bold hover:bg-slate-800 transition-colors shadow-sm flex items-center gap-1.5 focus:outline-none" 
                      disabled={isSubmitting}
                        onClick={() => initiateUpload(type)}
                    >
                      <Icon name="add_photo_alternate" className="text-[16px]" />
                      <span>Add {type}</span>
                    </button>
                  ))}
                </div>
                <div className="mt-4 flex items-center gap-3 text-slate-400 font-mono text-[10px] font-medium">
                  <span>Formats: JPEG, PNG, WEBP</span>
                  <span className="text-slate-300">•</span>
                  <span>Max size: 5MB/file</span>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {angles.map(angle => (
                  <div key={angle.id} className="bg-slate-50 rounded-xl p-2 border border-slate-200 flex flex-col gap-2 shadow-sm transition-all hover:bg-slate-100">
                    <div className="relative w-full aspect-[4/3] rounded-lg overflow-hidden bg-slate-200 flex items-center justify-center">
                      <img alt={angle.type} className="w-full h-full object-cover" src={angle.previewUrl} />
                      <div className="absolute top-2 left-2 px-2 py-0.5 rounded bg-slate-900/80 backdrop-blur-sm text-white font-mono text-[10px] flex items-center gap-1.5 shadow-sm">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                        <span>{angle.type}</span>
                      </div>
                    </div>
                    <div className="flex flex-col gap-1 px-1.5 pb-1 mt-1">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] text-slate-900 font-bold">{angle.type} Panel</span>
                        <span className="font-mono text-[9px] px-1 py-0.5 rounded font-semibold text-emerald-700 bg-emerald-100/50 border border-emerald-200">
                          Ready
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center justify-between pt-2 border-t border-slate-200 mt-1">
                        <button 
                          className="text-rose-600 hover:text-rose-800 text-[10px] font-bold py-1 focus:outline-none" 
                          disabled={isSubmitting || uploadedAngleIds.has(angle.id)}
                          aria-label={`Remove ${angle.type.toLowerCase()} photograph`}
                          onClick={() => {
                            setAngles(prev => prev.filter(a => a.id !== angle.id));
                            URL.revokeObjectURL(angle.previewUrl);
                          }}
                          type="button"
                        >
                          {uploadedAngleIds.has(angle.id) ? 'Uploaded' : 'Remove'}
                        </button>
                      </div>
                    </div>
                  </div>
                ))}

                <div className="bg-slate-50 border-2 border-dashed border-slate-200 rounded-xl p-4 flex flex-col items-center justify-center text-center opacity-80 min-h-[190px]">
                  <span className="text-xs font-bold text-slate-700 mb-3">Add Another Angle</span>
                  <div className="grid grid-cols-2 gap-2 w-full max-w-[200px]">
                    {(['FRONT', 'BACK', 'SIDE', 'OTHER'] as AngleType[]).map(type => (
                      <button 
                        key={type}
                        type="button"
                        className="px-2 py-1.5 rounded-lg bg-white border border-slate-200 text-slate-700 text-[10px] font-bold hover:bg-slate-100 transition-colors shadow-sm focus:outline-none" 
                        disabled={isSubmitting}
                        onClick={() => initiateUpload(type)}
                      >
                        {type}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            <div className="flex items-center gap-3 p-3.5 rounded-lg bg-slate-50 text-slate-700 border border-slate-200">
              <Icon name="info" className="text-slate-500 text-[20px]" />
              <div className="flex-1">
                <p className="text-xs text-slate-600">Include clear photographs of each panel with printed declarations.</p>
              </div>

            </div>
          </div>
        </div>}

        {/* Right Column: Metadata */}
        <div className="xl:col-span-5 flex flex-col space-y-6">
          <div className="bg-white p-5 sm:p-6 rounded-xl shadow-sm border border-slate-200 flex flex-col space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <Icon name="edit_note" className="text-slate-900 text-[20px]" />
                <h2 className="font-bold text-base text-slate-900">Inspection location</h2>
              </div>

            </div>
            
              <div className="space-y-1">
                <label htmlFor="inspection-location" className="text-sm font-semibold text-slate-800">Location or notes</label>
                <div className="flex items-center gap-2">
                  <input 
                    id="inspection-location"
                    disabled={isSubmitting || Boolean(intakeId)}
                    value={locationText}
                    onChange={(e) => setLocationText(e.target.value)}
                    className="w-full h-9 px-3 bg-slate-50 rounded-lg text-slate-900 font-mono text-xs border border-slate-200 focus:bg-white focus:ring-1 focus:ring-slate-900 transition-colors" 
                    type="text" 
                    placeholder="e.g. Mumbai Port Warehouse / Retail Cluster" 
                  />
                </div>
              </div>
          </div>

          {!administrativeIntake && <p className="text-sm text-slate-700" role="status">
            {angles.length ? `${angles.length} photograph${angles.length === 1 ? '' : 's'} selected. ${uploadedAngleIds.size} uploaded.`
              : 'Select at least one photograph to continue.'}
          </p>}
        </div>
      </div>

      <div className="portal-card flex flex-wrap items-center justify-between gap-3 p-4">
        {intakeId ? <Link className="portal-button" to={`/app/inspection/${intakeId}`}>Open saved inspection</Link> :
          <Link className="portal-button" to="/app">Back to dashboard</Link>}
        <button className="portal-button portal-button-primary" type="button"
          onClick={handleStartExtraction} disabled={isSubmitting || (!administrativeIntake && !angles.length && !uploadedAngleIds.size)}>
          {administrativeIntake ? (isSubmitting ? 'Creating dossier…' : 'Create dossier')
            : isSubmitting ? 'Saving photographs and extracting…' : intakeId ? 'Retry extraction' : 'Create inspection and extract'}
        </button>
        {isSubmitting && !administrativeIntake && <p role="status" className="w-full text-sm text-slate-600">Saving inspection and extracting declarations. This may take a moment.</p>}
      </div>
      
    </div>
  );
};

export default NewInspection;
