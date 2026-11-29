(function() {
    window.apiRequest = async function(path, options) {
        options = options || {};
        const headers = Object.assign({}, options.headers || {});
        const body = options.body;

        if (body !== undefined && !(body instanceof FormData)) {
            headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(body);
        }

        const response = await fetch('/api' + path, Object.assign({}, options, {
            headers,
            credentials: 'same-origin'
        }));
        const contentType = response.headers.get('content-type') || '';
        const data = contentType.includes('application/json')
            ? await response.json()
            : null;

        if (!response.ok) {
            throw new Error(data && data.erro ? data.erro : `Erro do servidor (${response.status}).`);
        }
        return data;
    };

    window.escaparHTML = function(valor) {
        return String(valor == null ? '' : valor).replace(/[&<>"']/g, function(caractere) {
            return {
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#39;'
            }[caractere];
        });
    };
})();
