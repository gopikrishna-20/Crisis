import { getMockIncidentById, listMockIncidents } from "./mockFusionEngine";

export const getIncidents = () => listMockIncidents();
export const getIncidentById = (id: string) => getMockIncidentById(id);
