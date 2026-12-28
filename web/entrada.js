// En un celular el instalador no sirve y algunas apps lo muestran como una pantalla en blanco: se manda a los pasos.
export default {
  fetch(pedido, entorno) {
    if (/iPhone|iPad|Android/.test(pedido.headers.get('User-Agent') || '')) {
      return new Response(null, { status: 302, headers: { Location: '/', 'Cache-Control': 'no-store', Vary: 'User-Agent' } });
    }
    return entorno.ASSETS.fetch(pedido);
  },
};
