import axios from 'axios';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import inventoryApi from '../../api/inventoryApi';
import api from '../../api/axiosInstance';

interface InventoryItem {
  id: number; name: string; unit: string; quantity: number; low_stock_threshold: number;
  product_id: string | null; is_active: boolean;
}
interface SalesReport {
  from: string; to: string; salesCount: number; totalAmount: number;
  byMethod: Record<string, { count: number; total: number }>;
  topProducts: { product_id: string; name: string; quantity: number; total_amount: number }[];
}
interface ProductOption { id: string; name: string; isAvailable: boolean }
interface EditDraft { id: number; name: string; unit: string; low_stock_threshold: string; product_id: string }

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
const formatQuantity = (value: number | string) => {
  const numericValue = Number(value);
  if (!Number.isFinite(numericValue)) return String(value);
  return new Intl.NumberFormat('es-CL', { maximumFractionDigits: 3 }).format(numericValue);
};
const formatInputQuantity = (value: number | string) => {
  const numericValue = Number(value);
  return Number.isFinite(numericValue) ? String(numericValue) : String(value);
};
const inputStyle = { boxSizing: 'border-box' as const, width: '100%', padding: 10, border: '1px solid #9ca3af', borderRadius: 6 };
const buttonStyle = { minHeight: 40, padding: '9px 13px', border: '1px solid #9ca3af', borderRadius: 7, background: '#fff', cursor: 'pointer', fontWeight: 700 as const };

export default function AdminInventory() {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [products, setProducts] = useState<ProductOption[]>([]);
  const [report, setReport] = useState<SalesReport | null>(null);
  const [from, setFrom] = useState(today());
  const [to, setTo] = useState(today());
  const [name, setName] = useState('');
  const [unit, setUnit] = useState('unidad');
  const [quantity, setQuantity] = useState('0');
  const [threshold, setThreshold] = useState('0');
  const [productId, setProductId] = useState('');
  const [editingItem, setEditingItem] = useState<EditDraft | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  const loadItems = useCallback(async () => {
    const { data } = await inventoryApi.get<InventoryItem[]>('/api/inventory/items');
    setItems(data);
  }, []);
  const loadReport = useCallback(async () => {
    const { data } = await inventoryApi.get<SalesReport>('/api/reports/sales', { params: { from, to } });
    setReport(data);
  }, [from, to]);

  useEffect(() => { void loadItems().catch(() => setMessage('No se pudo conectar con Inventario. Verifica que FastAPI esté disponible.')); }, [loadItems]);
  useEffect(() => { void api.get<ProductOption[]>('/products').then(({ data }) => setProducts(data)).catch(() => setProducts([])); }, []);
  useEffect(() => { void loadReport().catch(() => setReport(null)); }, [loadReport]);

  const createItem = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setMessage('');
    try {
      await inventoryApi.post('/api/inventory/items', { name, unit, quantity: Number(quantity), low_stock_threshold: Number(threshold), product_id: productId || null });
      setName(''); setQuantity('0'); setThreshold('0'); setProductId('');
      await loadItems(); setMessage('Ítem de inventario creado.');
    } catch (error) {
      setMessage(axios.isAxiosError(error) ? error.response?.data?.detail || 'No se pudo crear el ítem.' : 'No se pudo crear el ítem.');
    } finally { setBusy(false); }
  };

  const saveEdit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingItem) return;
    setBusy(true); setMessage('');
    try {
      await inventoryApi.patch(`/api/inventory/items/${editingItem.id}`, {
        name: editingItem.name,
        unit: editingItem.unit,
        low_stock_threshold: Number(editingItem.low_stock_threshold),
        product_id: editingItem.product_id || null,
      });
      setEditingItem(null);
      await loadItems();
      setMessage('Ítem de inventario actualizado.');
    } catch (error) {
      setMessage(axios.isAxiosError(error) ? error.response?.data?.detail || 'No se pudo actualizar el ítem.' : 'No se pudo actualizar el ítem.');
    } finally { setBusy(false); }
  };

  const deactivateItem = async (item: InventoryItem) => {
    if (!window.confirm(`¿Desactivar “${item.name}”? Su vínculo con el producto del menú se liberará.`)) return;
    setBusy(true); setMessage('');
    try {
      await inventoryApi.delete(`/api/inventory/items/${item.id}`);
      await loadItems();
      if (editingItem?.id === item.id) setEditingItem(null);
      setMessage('Ítem desactivado y vínculo de producto liberado.');
    } catch (error) {
      setMessage(axios.isAxiosError(error) ? error.response?.data?.detail || 'No se pudo desactivar el ítem.' : 'No se pudo desactivar el ítem.');
    } finally { setBusy(false); }
  };

  const movement = async (item: InventoryItem, movement_type: 'ENTRY' | 'WASTE') => {
    const raw = window.prompt(movement_type === 'ENTRY' ? `Cantidad que ingresa (${item.unit})` : `Cantidad de merma (${item.unit})`);
    if (!raw) return;
    const amount = Number(raw);
    if (!Number.isFinite(amount) || amount <= 0) { setMessage('Ingresa una cantidad mayor que cero.'); return; }
    try {
      await inventoryApi.post(`/api/inventory/items/${item.id}/movements`, { movement_type, quantity: amount });
      await loadItems(); setMessage('Movimiento registrado.');
    } catch (error) {
      setMessage(axios.isAxiosError(error) ? error.response?.data?.detail || 'No se pudo registrar el movimiento.' : 'No se pudo registrar el movimiento.');
    }
  };

  const downloadCsv = async () => {
    try {
      const { data } = await inventoryApi.get('/api/reports/sales.csv', { params: { from, to }, responseType: 'blob' });
      const url = URL.createObjectURL(data);
      const link = document.createElement('a'); link.href = url; link.download = `ventas-${from}-a-${to}.csv`; link.click();
      URL.revokeObjectURL(url);
    } catch { setMessage('No se pudo descargar el CSV.'); }
  };

  const linkedProducts = new Map(items.filter((item) => item.is_active && item.product_id).map((item) => [item.product_id as string, item]));

  return <main style={{ maxWidth: 1200, margin: '0 auto', padding: 24, fontFamily: 'sans-serif' }}>
    <h1>Inventario y Reportes</h1>
    <p>Stock actual, alertas y ventas registradas en caja.</p>
    {message && <p role="status" style={{ padding: 12, background: '#eff6ff', borderRadius: 8 }}>{message}</p>}
    <section style={card}>
      <h2>Agregar ítem</h2>
      <form onSubmit={(event) => void createItem(event)} style={formGrid}>
        <label>Nombre<input required value={name} onChange={(event) => setName(event.target.value)} style={inputStyle} /></label>
        <label>Unidad<input required value={unit} onChange={(event) => setUnit(event.target.value)} style={inputStyle} /></label>
        <label>Stock inicial<input type="number" min="0" step="0.001" value={quantity} onChange={(event) => setQuantity(event.target.value)} style={inputStyle} /></label>
        <label>Umbral de alerta<input type="number" min="0" step="0.001" value={threshold} onChange={(event) => setThreshold(event.target.value)} style={inputStyle} /></label>
        <label>Producto del menú (opcional)<select value={productId} onChange={(event) => setProductId(event.target.value)} style={inputStyle}><option value="">Insumo independiente</option>{products.map((product) => {
          const linked = linkedProducts.has(product.id);
          return <option key={product.id} value={product.id} disabled={linked}>{product.name}{product.isAvailable ? '' : ' (no disponible)'}{linked ? ' (ya vinculado)' : ''}</option>;
        })}</select></label>
        <button disabled={busy} style={{ ...buttonStyle, alignSelf: 'end', color: '#fff', background: '#166534' }}>{busy ? 'Guardando…' : 'Crear ítem'}</button>
      </form>
    </section>
    <section style={card}>
      <h2>Stock</h2>
      {items.length === 0 ? <p>No hay ítems de inventario o el servicio todavía no está disponible.</p> : <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead><tr><th style={th}>Ítem</th><th style={th}>Stock</th><th style={th}>Alerta bajo</th><th style={th}>Acciones</th></tr></thead>
        <tbody>{items.map((item) => <tr key={item.id}>
          <td style={td}>{item.name} <small>({item.unit})</small></td><td style={td}>{formatQuantity(item.quantity)}</td><td style={td}>{formatQuantity(item.low_stock_threshold)}</td>
          <td style={td}>
            <button style={buttonStyle} onClick={() => setEditingItem({ id: item.id, name: item.name, unit: item.unit, low_stock_threshold: String(item.low_stock_threshold), product_id: item.product_id || '' })}>Editar</button>{' '}
            <button style={buttonStyle} disabled={busy} onClick={() => void deactivateItem(item)}>Desactivar</button>{' '}
            <button style={buttonStyle} onClick={() => void movement(item, 'ENTRY')}>Registrar entrada</button>{' '}
            <button style={buttonStyle} onClick={() => void movement(item, 'WASTE')}>Registrar merma</button>
          </td>
        </tr>)}</tbody>
      </table></div>}
    </section>
    {editingItem && <div role="presentation" style={modalBackdrop} onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setEditingItem(null); }}>
      <section role="dialog" aria-modal="true" aria-labelledby="edit-inventory-title" style={modalStyle}>
        <h2 id="edit-inventory-title" style={{ marginTop: 0 }}>Editar ítem de inventario</h2>
        <form onSubmit={(event) => void saveEdit(event)} style={{ display: 'grid', gap: 12 }}>
          <label>Nombre<input required value={editingItem.name} onChange={(event) => setEditingItem({ ...editingItem, name: event.target.value })} style={inputStyle} /></label>
          <label>Unidad<input required value={editingItem.unit} onChange={(event) => setEditingItem({ ...editingItem, unit: event.target.value })} style={inputStyle} /></label>
          <label>Umbral de alerta<input required type="number" min="0" step="0.001" value={formatInputQuantity(editingItem.low_stock_threshold)} onChange={(event) => setEditingItem({ ...editingItem, low_stock_threshold: event.target.value })} style={inputStyle} /></label>
          <label>Producto del menú (opcional)<select value={editingItem.product_id} onChange={(event) => setEditingItem({ ...editingItem, product_id: event.target.value })} style={inputStyle}>
            <option value="">Insumo independiente</option>
            {products.map((product) => {
              const linkedItem = linkedProducts.get(product.id);
              const linkedElsewhere = linkedItem && linkedItem.id !== editingItem.id;
              const linkedHere = linkedItem?.id === editingItem.id;
              return <option key={product.id} value={product.id} disabled={Boolean(linkedElsewhere)}>
                {product.name}{product.isAvailable ? '' : ' (no disponible)'}{linkedElsewhere ? ' (ya vinculado)' : linkedHere ? ' (vinculado a este ítem)' : ''}
              </option>;
            })}
          </select></label>
          <div style={{ display: 'flex', justifyContent: 'end', gap: 8, marginTop: 6 }}>
            <button type="button" disabled={busy} onClick={() => setEditingItem(null)} style={buttonStyle}>Cancelar</button>
            <button type="submit" disabled={busy} style={{ ...buttonStyle, color: '#fff', background: '#166534' }}>{busy ? 'Guardando…' : 'Guardar cambios'}</button>
          </div>
        </form>
      </section>
    </div>}
    <section style={card}>
      <h2>Reporte de ventas</h2>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'end' }}>
        <label>Desde<input type="date" value={from} onChange={(event) => setFrom(event.target.value)} style={inputStyle} /></label>
        <label>Hasta<input type="date" value={to} onChange={(event) => setTo(event.target.value)} style={inputStyle} /></label>
        <button onClick={() => void loadReport().catch(() => setMessage('No se pudo cargar el reporte.'))} style={buttonStyle}>Actualizar reporte</button>
        <button onClick={() => void downloadCsv()} style={buttonStyle}>Exportar CSV</button>
      </div>
      {report ? <><p><strong>{report.salesCount} cobros</strong> · Total: <strong>${Number(report.totalAmount).toLocaleString()}</strong></p>
        <h3>Productos más vendidos</h3>
        {report.topProducts.length ? <ol>{report.topProducts.slice(0, 10).map((product) => <li key={product.product_id}>{product.name}: {product.quantity} unidades · ${Number(product.total_amount).toLocaleString()}</li>)}</ol> : <p>Sin ventas en este rango.</p>}
      </> : <p>Reporte no disponible por ahora.</p>}
    </section>
  </main>;
}

const card = { marginTop: 20, padding: 18, border: '1px solid #d1d5db', borderRadius: 12, background: '#fff' };
const formGrid = { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12 };
const th = { padding: 10, textAlign: 'left' as const, borderBottom: '1px solid #d1d5db' };
const td = { padding: 10, borderBottom: '1px solid #e5e7eb' };
const modalBackdrop = { position: 'fixed' as const, inset: 0, zIndex: 50, display: 'grid', placeItems: 'center', padding: 16, background: 'rgba(0,0,0,.5)' };
const modalStyle = { width: 'min(100%, 480px)', padding: 22, borderRadius: 12, background: '#fff', boxShadow: '0 16px 48px rgba(0,0,0,.24)' };
