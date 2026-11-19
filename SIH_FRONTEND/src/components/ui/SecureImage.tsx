import React, { useState, useEffect, useRef, useCallback } from 'react';
import type { ImageRenderMetrics } from './boundingBoxGeometry.ts';

interface SecureImageProps extends React.ImgHTMLAttributes<HTMLImageElement> {
  src: string;
  onImageMetricsChange?: (metrics: ImageRenderMetrics | null) => void;
}

const SecureImage: React.FC<SecureImageProps> = ({
  src,
  alt,
  onImageMetricsChange,
  onLoad,
  ...props
}) => {
  const [loadedImage, setLoadedImage] = useState<{ src: string; url: string } | null>(null);
  const [errorSrc, setErrorSrc] = useState<string | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const metricsCallbackRef = useRef(onImageMetricsChange);

  useEffect(() => {
    metricsCallbackRef.current = onImageMetricsChange;
  }, [onImageMetricsChange]);

  const objectUrl = loadedImage?.src === src ? loadedImage.url : null;
  const error = errorSrc === src;

  const emitMetrics = useCallback(() => {
    const img = imgRef.current;
    if (!img || img.naturalWidth <= 0 || img.naturalHeight <= 0 || img.clientWidth <= 0 || img.clientHeight <= 0) {
      return;
    }
    metricsCallbackRef.current?.({
      clientWidth: img.clientWidth,
      clientHeight: img.clientHeight,
      naturalWidth: img.naturalWidth,
      naturalHeight: img.naturalHeight,
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    let urlToRevoke: string | null = null;

    if (!src) return;

    const fetchImage = async () => {
      try {
        const response = await fetch(src, {
          credentials: 'include'
        });

        if (!response.ok) {
          throw new Error(`Failed to fetch image: ${response.status}`);
        }

        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        urlToRevoke = url;
        setLoadedImage({ src, url });
      } catch (err) {
        if (!cancelled) {
          console.error("SecureImage fetch error:", err);
          setErrorSrc(src);
        }
      }
    };

    fetchImage();

    return () => {
      cancelled = true;
      metricsCallbackRef.current?.(null);
      if (urlToRevoke) {
        URL.revokeObjectURL(urlToRevoke);
      }
    };
  }, [src]);

  useEffect(() => {
    const img = imgRef.current;
    if (!objectUrl || !img) {
      return;
    }

    emitMetrics();
    if (typeof ResizeObserver === 'undefined') {
      return;
    }

    const observer = new ResizeObserver(() => {
      emitMetrics();
    });
    observer.observe(img);
    return () => {
      observer.disconnect();
    };
  }, [objectUrl, emitMetrics]);

  if (error || !src) {
    return (
      <div className={`flex items-center justify-center bg-slate-100 text-slate-400 ${props.className || ''}`} style={props.style}>
        <span>{alt || 'Image Error'}</span>
      </div>
    );
  }

  if (!objectUrl) {
    return (
      <div className={`flex items-center justify-center bg-slate-50 text-slate-400 animate-pulse ${props.className || ''}`} style={props.style}>
        <span>Loading...</span>
      </div>
    );
  }

  const handleLoad: React.ReactEventHandler<HTMLImageElement> = (e) => {
    emitMetrics();
    onLoad?.(e);
  };

  return <img ref={imgRef} src={objectUrl} alt={alt} onLoad={handleLoad} {...props} />;
};

export default SecureImage;
