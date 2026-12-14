import axios from 'axios';

const baseURL = import.meta.env.VITE_INVENTORY_API_URL || 'http://localhost:8000';

const inventoryApi = axios.create({ baseURL, headers: { 'Content-Type': 'application/json' } });
inventoryApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export default inventoryApi;
