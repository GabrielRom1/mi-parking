// Admin user list: filters the table as the admin types, and saves the role changes together with "Guardar cambios".
(() => {
	const $ = (selector, root = document) => root.querySelector(selector);
	const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

	const page = $('[data-users-page]');
	if (!page) return;

	const search = $('[data-user-search]', page);
	const roleFilter = $('[data-user-role-filter]', page);
	const rows = $$('[data-user-row]', page);
	const empty = $('[data-users-empty]', page);
	const count = $('[data-users-count]', page);
	const status = $('[data-users-status]', page);

	// Lowercase without accents.
	const normalize = (text) => text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();

	function applyFilters() {
		const text = normalize(search.value);
		const role = roleFilter.value;
		let shown = 0;
		for (const row of rows) {
			const match = normalize(row.dataset.search).includes(text) && (!role || row.dataset.role === role);
			row.hidden = !match;
			if (match) shown += 1;
		}
		count.textContent = `${shown} ${shown === 1 ? 'usuario' : 'usuarios'}`;
		if (rows.length) empty.hidden = shown > 0;

		// Keep the filters in the address, so reloading the page keeps them.
		const params = new URLSearchParams();
		if (search.value.trim()) params.set('q', search.value.trim());
		if (role) params.set('role', role);
		const query = params.toString();
		history.replaceState(null, '', query ? `?${query}` : location.pathname);
	}

	function showStatus(message, isError) {
		status.textContent = message;
		status.toggleAttribute('data-error', isError);
		status.hidden = false;
	}

	const form = $('[data-roles-form]', page);
	const saveButton = $('[data-save]', form);
	const discardButton = $('[data-discard]', form);
	const changeCount = $('[data-change-count]', form);
	const selects = $$('[data-role-select]', page);

	// Each select remembers its saved role; a different value is a pending change.
	const pending = () => selects.filter((select) => select.value !== select.dataset.saved);

	function updatePending() {
		const changed = pending();
		for (const select of selects) {
			select.closest('[data-user-row]').toggleAttribute('data-changed', changed.includes(select));
		}
		saveButton.disabled = discardButton.disabled = changed.length === 0;
		changeCount.textContent = changed.length ? `(${changed.length})` : '';
	}

	async function saveAll() {
		const changed = pending();
		if (!changed.length) return;
		// Read the form before disabling anything: disabled fields are left out of FormData.
		const body = new FormData(form);
		for (const select of changed) body.append(`role-${select.dataset.userId}`, select.value);
		for (const control of [...selects, saveButton, discardButton]) control.disabled = true;
		try {
			const response = await fetch(form.action, {
				method: 'POST',
				body,
				headers: { Accept: 'application/json' },
			});
			// An expired session redirects to the login page.
			if (response.redirected) {
				window.location.assign(response.url);
				return;
			}
			const data = await response.json().catch(() => ({}));
			if (!response.ok) {
				// Nothing was saved; the changes stay pending so the admin can fix them.
				showStatus(data.message || 'No pudimos guardar los cambios. Inténtalo de nuevo.', true);
				return;
			}
			for (const select of changed) {
				select.dataset.saved = select.value;
				select.closest('[data-user-row]').dataset.role = select.value;
				// A user without a role had a "Sin rol" placeholder; it can't be picked again.
				$('option[value=""]', select)?.remove();
			}
			showStatus(data.message, false);
		} catch (error) {
			showStatus('No se pudo conectar con el servidor. Inténtalo de nuevo.', true);
		} finally {
			for (const select of selects) select.disabled = false;
			updatePending();
		}
	}

	for (const select of selects) {
		select.dataset.saved = select.value;
		select.addEventListener('change', updatePending);
	}
	form.addEventListener('submit', (event) => {
		event.preventDefault();
		saveAll();
	});
	discardButton.addEventListener('click', () => {
		for (const select of pending()) select.value = select.dataset.saved;
		updatePending();
	});
	// Warn before leaving the page with changes that weren't saved.
	window.addEventListener('beforeunload', (event) => {
		if (!pending().length) return;
		event.preventDefault();
		event.returnValue = ''; // older browsers need this as well
	});

	search.addEventListener('input', applyFilters);
	roleFilter.addEventListener('change', applyFilters);
	applyFilters();
	updatePending();
})();
