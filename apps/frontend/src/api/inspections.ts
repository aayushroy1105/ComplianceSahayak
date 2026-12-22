import { ApiClient } from './client';
import type { 
  InspectionCreateRequest, 
  InspectionCreateResponse, 
  InspectionDetailResponse,
  InspectionImageResponse,
  InspectionListResponse,
  LocationMarkersResponse,
  WorkflowCounts,
} from './types';

export const inspectionsApi = {
  deleteDossier: (id: string) => ApiClient.delete<void>(`/inspections/${id}`),

  createInspection: async (data: InspectionCreateRequest): Promise<InspectionCreateResponse> => {
    return ApiClient.post<InspectionCreateResponse>('/inspections', data);
  },

  uploadImage: async (inspectionId: string, imageFile: File, imageType: string = 'FRONT'): Promise<InspectionImageResponse> => {
    const formData = new FormData();
    formData.append('image', imageFile);
    formData.append('image_type', imageType);

    return ApiClient.post<InspectionImageResponse>(`/inspections/${inspectionId}/images`, formData);
  },

  analyze: async (inspectionId: string): Promise<InspectionDetailResponse> => {
    return ApiClient.post<InspectionDetailResponse>(`/inspections/${inspectionId}/extract`);
  },

  getInspection: async (inspectionId: string): Promise<InspectionDetailResponse> => {
    return ApiClient.get<InspectionDetailResponse>(`/inspections/${inspectionId}`);
  },

  lock: (id: string, assessment_id: string, decision_id: string, acknowledge_inconclusive: boolean) =>
    ApiClient.post<void>(`/inspections/${id}/lock`, { assessment_id, decision_id, acknowledge_inconclusive }),

  archiveImage: (id: string, imageId: string, reason: string) =>
    ApiClient.post<void>(`/inspections/${id}/images/${imageId}/archive`, { reason }),

  replaceImage: (id: string, imageId: string, file: File, reason: string) => {
    const input = new FormData();
    input.append('image', file);
    input.append('reason', reason);
    return ApiClient.post<InspectionImageResponse>(`/inspections/${id}/images/${imageId}/replace`, input);
  },
  getInspections: async (params?: Record<string, any>): Promise<InspectionListResponse> => {
    return ApiClient.get<InspectionListResponse>('/inspections', params);
  },

  getWorkflowCounts: () => ApiClient.get<WorkflowCounts>('/inspections/summary'),

  getLocations: async (params?: Record<string, any>): Promise<LocationMarkersResponse> => {
    return ApiClient.get<LocationMarkersResponse>('/inspections/locations', params);
  },

  issueNotice: async (inspectionId: string, remarks?: string): Promise<any> => {
    return ApiClient.post<any>(`/inspections/${inspectionId}/notice`, { remarks });
  },

  getNotices: async (inspectionId: string): Promise<any[]> => {
    return ApiClient.get<any[]>(`/inspections/${inspectionId}/notices`);
  },
};

export async function getAllInspections() {
  const first = await inspectionsApi.getInspections({ page: 1, page_size: 100 });
  const items = [...first.items];
  for (let page = 2; page <= first.pagination.total_pages; page++) {
    items.push(...(await inspectionsApi.getInspections({ page, page_size: 100 })).items);
  }
  return [...new Map(items.map(item => [item.id, item])).values()];
}
