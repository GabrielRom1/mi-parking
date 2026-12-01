// Incident reports (admin, REQ.4.2): opens each report in a modal and saves its review.
(() => {
	const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
	const $ = (selector, root = document) => root.querySelector(selector);
	const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

	const page = $('[data-incidents-page]');
	const list = $('[data-incident-list]');
	const listHead = $('[data-incident-list-head]');
	const empty = $('[data-incident-empty]');
	const dialog = $('[data-incident-dialog]');
	const panel = $('[data-incident-panel]');
	const toastLayer = $('[data-toasts]');
	const statusFilter = page.dataset.statusFilter;
	let submitting = false;

	// ---- Toasts (same as Lot Management) ----

	function bringToastsToFront() {
		if (!toastLayer.showPopover) return;
		toastLayer.toggleAttribute('data-over-dialog', dialog.open);
		if (toastLayer.matches(':popover-open')) toastLayer.hidePopover();
		toastLayer.showPopover();
	}

	function dismissToast(toast) {
		if (!toast.isConnected || toast.dataset.closing !== undefined) return;
		const remove = () => {
			toast.remove();
			if (!toastLayer.childElementCount && toastLayer.hidePopover) toastLayer.hidePopover();
		};
		if (reduceMotion.matches) {
			remove();
			return;
		}
		toast.dataset.closing = '';
		toast.addEventListener('animationend', remove, { once: true });
		setTimeout(remove, 400);
	}

	function showToast({ tone = 'success', title, message }) {
		const toast = $('#toast-template').content.firstElementChild.cloneNode(true);
		toast.dataset.tone = tone;
		toast.setAttribute('role', tone === 'error' ? 'alert' : 'status');
		$('[data-toast-title]', toast).textContent = title;
		$('[data-toast-message]', toast).textContent = message;
		$('[data-toast-close]', toast).addEventListener('click', () => dismissToast(toast));
		toastLayer.replaceChildren(toast);
		bringToastsToFront();
		setTimeout(() => dismissToast(toast), tone === 'error' ? 8000 : 5000);
	}

	function followLoginRedirect(response) {
		if (response.redirected) window.location.assign(response.url);
		return response.redirected;
	}

	// ---- Modal ----

	// While a report is open the address bar shows /admin/incidents/<id>, so a
	// refresh or a shared link opens the same report. The list filter is kept.
	function setPath(path) {
		history.replaceState(history.state, '', path + window.location.search);
	}

	async function openReport(link) {
		if (link.hasAttribute('aria-busy')) return;
		link.setAttribute('aria-busy', 'true');
		try {
			const response = await fetch(link.dataset.panelUrl, { headers: { Accept: 'text/html' } });
			if (followLoginRedirect(response)) return;
			if (!response.ok) throw new Error();
			panel.innerHTML = await response.text();
			dialog.showModal();
			setPath(new URL(link.href).pathname);
		} catch {
			showToast({
				tone: 'error',
				title: 'No se pudo abrir el incidente',
				message: 'Revisa tu conexión e inténtalo de nuevo.',
			});
		} finally {
			link.removeAttribute('aria-busy');
		}
	}

	list.addEventListener('click', (event) => {
		const link = event.target.closest('[data-incident-open]');
		// Let modified clicks (new tab, etc.) follow the link.
		if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
		event.preventDefault();
		openReport(link);
	});

	dialog.addEventListener('close', () => {
		// The page can render the dialog already open; see the end of this file.
		if (dialog.open) return;
		setPath(page.dataset.listUrl);
		if (toastLayer.childElementCount) bringToastsToFront();
	});

	// A click on the dimmed backdrop lands on the <dialog> itself. Both ends of the
	// click must be on it, so selecting text in the notes and releasing outside doesn't close it.
	let pressedBackdrop = false;
	dialog.addEventListener('mousedown', (event) => {
		pressedBackdrop = event.target === dialog;
	});
	dialog.addEventListener('click', (event) => {
		if (pressedBackdrop && event.target === dialog) dialog.close();
		pressedBackdrop = false;
	});

	// ---- Saving ----

	function setSubmitting(form, busy) {
		submitting = busy;
		const button = $('[data-submit]', form);
		if (!button) return;
		button.disabled = busy;
		$('[data-submit-idle]', button).hidden = busy;
		$('[data-submit-busy]', button).hidden = !busy;
		$('[data-submit-label]', button).textContent = busy ? 'Guardando…' : 'Guardar cambios';
	}

	function updateList({ row_html: rowHtml, status, counts }) {
		const template = document.createElement('template');
		template.innerHTML = rowHtml.trim();
		const row = template.content.firstElementChild;
		const current = $(`[data-incident-row="${row.dataset.incidentRow}"]`, list);
		// With a status filter, a report that no longer matches leaves the list.
		if (statusFilter && status !== statusFilter) current?.remove();
		else current?.replaceWith(row);

		const hasRows = list.childElementCount > 0;
		listHead.hidden = !hasRows;
		empty.hidden = hasRows;
		$$('[data-count]').forEach((badge) => {
			badge.textContent = counts[badge.dataset.count] ?? 0;
		});
		return row.isConnected ? $('[data-incident-open]', row) : null;
	}

	panel.addEventListener('submit', async (event) => {
		// The close and Cancel buttons use formmethod="dialog"; let them close the modal.
		if (event.submitter?.formMethod === 'dialog') return;
		event.preventDefault();
		const form = event.target;
		if (submitting) return;

		setSubmitting(form, true);
		try {
			const response = await fetch(form.action, {
				method: 'POST',
				body: new FormData(form),
				headers: { Accept: 'application/json' },
			});
			if (followLoginRedirect(response)) return;
			const data = await response.json().catch(() => ({}));
			if (response.status === 422 && data.panel_html) {
				panel.innerHTML = data.panel_html;
				$('[aria-invalid="true"]', panel)?.focus();
				return;
			}
			if (!response.ok) throw new Error(data.message);

			const link = updateList(data);
			dialog.close();
			link?.focus();
			showToast({ title: 'Incidente actualizado', message: data.message });
		} catch (error) {
			showToast({
				tone: 'error',
				title: 'No se guardaron los cambios',
				message: error.message || 'Revisa tu conexión e inténtalo de nuevo.',
			});
		} finally {
			setSubmitting(form, false);
		}
	});

	// /admin/incidents/<id> renders the dialog with `open`, so it shows without
	// JavaScript too. Reopen it as a modal so it gets the backdrop and focus trap.
	if (dialog.hasAttribute('data-open-on-load')) {
		dialog.removeAttribute('data-open-on-load');
		dialog.removeAttribute('open');
		dialog.showModal();
	}
})();
