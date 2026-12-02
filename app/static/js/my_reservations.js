(() => {
	const page = document.querySelector('[data-my-reservations]');
	if (!page) return;

	const MAX_PHOTO_BYTES = 5 * 1024 * 1024;
	const GENERIC_ERROR = 'No pudimos completar la acción. Inténtalo de nuevo.';

	const dialogs = Object.fromEntries(
		[...document.querySelectorAll('[data-dialog]')].map((dialog) => [dialog.dataset.dialog, dialog]),
	);


	async function post(url, body) {
		let response;
		try {
			response = await fetch(url, { method: 'POST', body, headers: { Accept: 'application/json' } });
		} catch {
			throw new Error('No pudimos conectarnos. Revisa tu conexión e inténtalo de nuevo.');
		}
		const data = await response.json().catch(() => ({}));
		if (!response.ok) throw new Error(data.message || GENERIC_ERROR);
		return data;
	}

	async function getJson(url) {
		let response;
		try {
			response = await fetch(url, { headers: { Accept: 'application/json' } });
		} catch {
			throw new Error('No pudimos conectarnos. Revisa tu conexión e inténtalo de nuevo.');
		}
		const data = await response.json().catch(() => ({}));
		if (!response.ok) throw new Error(data.message || GENERIC_ERROR);
		return data;
	}

	// Toasts (include/toasts.html), the same ones Lot Management shows.
	const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
	const toastLayer = document.querySelector('[data-toasts]');
	const PENDING_TOAST = 'my-reservations-toast';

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
		const toast = document.querySelector('#toast-template').content.firstElementChild.cloneNode(true);
		toast.dataset.tone = tone;
		toast.setAttribute('role', tone === 'error' ? 'alert' : 'status');
		toast.querySelector('[data-toast-title]').textContent = title;
		toast.querySelector('[data-toast-message]').textContent = message || '';
		toast.querySelector('[data-toast-close]').addEventListener('click', () => dismissToast(toast));
		toastLayer.replaceChildren(toast);
		if (toastLayer.showPopover) {
			// Re-open so it stays above any dialog that is open.
			if (toastLayer.matches(':popover-open')) toastLayer.hidePopover();
			toastLayer.showPopover();
		}
		setTimeout(() => dismissToast(toast), tone === 'error' ? 8000 : 5000);
	}

	// The actions reload the page to show the new state, so the toast waits in sessionStorage.
	function reloadWithToast(title, message) {
		sessionStorage.setItem(PENDING_TOAST, JSON.stringify({ title, message }));
		window.location.reload();
	}

	const pending = sessionStorage.getItem(PENDING_TOAST);
	if (pending) {
		sessionStorage.removeItem(PENDING_TOAST);
		try {
			showToast(JSON.parse(pending));
		} catch {}
	}

	function showError(dialog, message) {
		const box = dialog.querySelector('[data-error]');
		box.textContent = message;
		box.hidden = !message;
	}

	function setDetails(dialog, rows) {
		const list = dialog.querySelector('[data-details]');
		list.replaceChildren(...rows.flatMap(([label, value]) => {
			const dt = document.createElement('dt');
			dt.className = 'text-[13px] text-ink/60';
			dt.textContent = label;
			const dd = document.createElement('dd');
			dd.className = 'font-semibold';
			dd.textContent = value;
			return [dt, dd];
		}));
	}

	function setText(dialog, selector, text) {
		dialog.querySelector(selector).textContent = text;
	}

	function spotText(info) {
		return info.floor ? `Espacio ${info.spot} · Piso ${info.floor}` : `Espacio ${info.spot}`;
	}

	function open(name, info) {
		const dialog = dialogs[name];
		const form = dialog.querySelector('[data-form]');
		form.reset();
		showError(dialog, '');
		dialog.querySelectorAll('[data-submit]').forEach((button) => { button.disabled = false; });
		dialog.info = info;
		setup[name]?.(dialog, info);
		dialog.showModal();
		return dialog;
	}

	const search = page.querySelector('[data-search]');
	const filterButtons = page.querySelectorAll('[data-filter]');
	const noResults = page.querySelector('[data-no-results]');
	let status = 'all';

	function applyFilters() {
		const query = search.value.trim().toLowerCase();
		let anyVisible = false;
		page.querySelectorAll('[data-section]').forEach((section) => {
			let sectionVisible = false;
			section.querySelectorAll('[data-reservation]').forEach((card) => {
				const show = (status === 'all' || card.dataset.status === status) && card.dataset.search.includes(query);
				card.hidden = !show;
				sectionVisible ||= show;
			});
			section.hidden = !sectionVisible;
			anyVisible ||= sectionVisible;
		});
		noResults.hidden = anyVisible || !page.querySelector('[data-reservation]');
	}

	search.addEventListener('input', applyFilters);
	filterButtons.forEach((button) => {
		button.addEventListener('click', () => {
			status = button.dataset.filter;
			filterButtons.forEach((other) => other.setAttribute('aria-checked', String(other === button)));
			applyFilters();
		});
	});

	const setup = {
		cancel(dialog, info) {
			setText(dialog, '[data-title]', '¿Cancelar esta reservación?');
			setText(dialog, '[data-subtitle]', '¿Seguro que quieres cancelarla? El espacio se libera enseguida y te llegará un correo de cancelación.');
			setDetails(dialog, [['Lote', info.lot], ['Espacio', spotText(info)], ['Cuándo', `${info.date} · ${info.start} – ${info.end}`]]);
		},

		checkout(dialog, info) {
			setText(dialog, '[data-title]', `¿Check out de ${info.lot}?`);
			setText(dialog, '[data-subtitle]', `Tu reservación dura hasta las ${info.end}. Si haces check out ahora, el espacio ${info.spot} queda libre para otras personas.`);
			setDetails(dialog, [['Espacio', spotText(info)], ['Comenzó', `Hoy, ${info.start}`], ['Termina', `Hoy, ${info.end}`]]);
			setText(dialog, '[data-extend-hint]', `Si el espacio ${info.spot} está libre después de las ${info.end}, puedes extender tu reservación.`);

			// The backend decides the options: free spot, closing time, extension limit.
			const select = dialog.querySelector('[data-extend-select]');
			const extendButton = dialog.querySelector('[data-extend]');
			select.replaceChildren(new Option('Cargando…', ''));
			select.disabled = true;
			extendButton.disabled = true;
			getJson(info.urls.extend).then(({ options = [] }) => {
				if (dialog.info !== info) return; // the dialog was reopened for another reservation
				select.replaceChildren(...options.map(({ value, label }) => new Option(label, value)));
				const canExtend = options.length > 0;
				select.disabled = !canExtend;
				extendButton.disabled = !canExtend;
				if (!canExtend) setText(dialog, '[data-extend-hint]', 'Esta reservación no se puede extender en este momento.');
			}).catch((error) => {
				if (dialog.info !== info) return;
				select.replaceChildren();
				showError(dialog, error.message);
			});
		},

		incident(dialog, info) {
			setText(dialog, '[data-subtitle]', `${info.lot} · ${info.spot} · Hoy ${info.start} – ${info.end}`);
			setText(dialog, '[data-photo-label]', 'Haz clic para subir o arrastra una foto aquí');
		},
	};


	page.addEventListener('click', async (event) => {
		const card = event.target.closest('[data-reservation]');
		if (!card) return;
		const info = JSON.parse(card.dataset.info);

		const opener = event.target.closest('[data-open]');
		if (opener) {
			open(opener.dataset.open, info);
			return;
		}

		const checkIn = event.target.closest('[data-check-in]');
		if (checkIn) {
			checkIn.disabled = true;
			try {
				const data = await post(info.urls.check_in, new FormData(dialogs.cancel.querySelector('[data-form]')));
				reloadWithToast('Check-in registrado', data.message);
			} catch (error) {
				showToast({ tone: 'error', title: 'No se pudo hacer check-in', message: error.message });
				checkIn.disabled = false;
			}
		}
	});

	Object.values(dialogs).forEach((dialog) => {
		dialog.addEventListener('click', (event) => {
			if (event.target === dialog || event.target.closest('[data-close-dialog]')) {
				dialog.close();
				// With a replacement still pending, the close handler declines it and reloads with its message.
				const declining = dialog.replacement && !dialog.decided;
				if (event.target.closest('[data-reload]') && !declining) window.location.reload();
			}
		});
	});

	// Submitting 

	async function submitDialog(dialog, button, action) {
		button.disabled = true;
		showError(dialog, '');
		try {
			await action();
		} catch (error) {
			showError(dialog, error.message);
			button.disabled = false;
		}
	}

	dialogs.cancel.querySelector('[data-form]').addEventListener('submit', (event) => {
		event.preventDefault();
		const dialog = dialogs.cancel;
		submitDialog(dialog, dialog.querySelector('[data-submit]'), async () => {
			const data = await post(dialog.info.urls.cancel, new FormData(event.target));
			reloadWithToast('Reservación cancelada', data.message);
		});
	});

	dialogs.checkout.querySelector('[data-form]').addEventListener('submit', (event) => {
		event.preventDefault();
		const dialog = dialogs.checkout;
		submitDialog(dialog, dialog.querySelector('[data-submit]'), async () => {
			const body = new FormData(event.target);
			body.delete('new_end');
			const data = await post(dialog.info.urls.check_out, body);
			reloadWithToast('Check-out registrado', data.message);
		});
	});

	dialogs.checkout.querySelector('[data-extend]').addEventListener('click', (event) => {
		const dialog = dialogs.checkout;
		submitDialog(dialog, event.currentTarget, async () => {
			const data = await post(dialog.info.urls.extend, new FormData(dialog.querySelector('[data-form]')));
			reloadWithToast('Reservación extendida', data.message);
		});
	});

	// Incident 

	const incidentForm = dialogs.incident.querySelector('[data-form]');
	const photoInput = incidentForm.querySelector('[data-photo]');
	const dropzone = incidentForm.querySelector('[data-dropzone]');

	function showPhotoName() {
		const file = photoInput.files[0];
		setText(dialogs.incident, '[data-photo-label]', file ? file.name : 'Haz clic para subir o arrastra una foto aquí');
	}

	photoInput.addEventListener('change', showPhotoName);
	dropzone.addEventListener('dragover', (event) => {
		event.preventDefault();
		dropzone.classList.add('border-brand');
	});
	dropzone.addEventListener('dragleave', () => dropzone.classList.remove('border-brand'));
	dropzone.addEventListener('drop', (event) => {
		event.preventDefault();
		dropzone.classList.remove('border-brand');
		if (event.dataTransfer.files.length) {
			photoInput.files = event.dataTransfer.files;
			showPhotoName();
		}
	});

	function incidentProblem(form) {
		const type = form.incident_type.value;
		const description = form.description.value.trim();
		const photo = photoInput.files[0];
		if (photo && !['image/jpeg', 'image/png'].includes(photo.type)) return 'La foto debe ser JPG o PNG.';
		if (photo && photo.size > MAX_PHOTO_BYTES) return 'La foto no puede pasar de 5 MB.';
		if (!description && (type === 'Other' || !photo)) return 'Describe lo que pasó o añade una foto.';
		return null;
	}

	incidentForm.addEventListener('submit', (event) => {
		event.preventDefault();
		const dialog = dialogs.incident;
		const problem = incidentProblem(incidentForm);
		if (problem) {
			showError(dialog, problem);
			return;
		}
		submitDialog(dialog, dialog.querySelector('[data-submit]'), async () => {
			const result = await post(dialog.info.urls.incident, new FormData(incidentForm));
			dialog.close();
			showIncidentResult(dialog.info, result);
		});
	});

	//  result and replacement 

	function showIncidentResult(info, result) {
		const dialog = open('incident-result', info);
		const replacement = result.replacement || null;
		dialog.replacement = replacement;
		dialog.decided = false;

		setText(dialog, '[data-title]', result.report_id ? `Reporte #${result.report_id} enviado` : 'Reporte enviado');
		setText(dialog, '[data-subtitle]', replacement
			? 'Le avisamos a administración. También encontramos un espacio de reemplazo para el resto de tu reservación:'
			: 'Le avisamos a administración y van a revisar tu reporte.');

		dialog.querySelector('[data-replacement]').hidden = !replacement;
		dialog.querySelector('[data-replacement-note]').hidden = !replacement;
		dialog.querySelector('[data-no-replacement]').hidden = Boolean(replacement);
		dialog.querySelector('[data-replacement-only]').hidden = !replacement;
		dialog.querySelector('[data-no-replacement-only]').hidden = Boolean(replacement);
		const close = dialog.querySelector('[data-close-dialog][data-reload]');
		close.textContent = replacement ? close.dataset.labelReplacement : close.dataset.labelNone;

		if (replacement) {
			setText(dialog, '[data-replacement-title]', `${replacement.lot} · Espacio ${replacement.label}`);
			setText(dialog, '[data-replacement-detail]', `Piso ${replacement.floor} · ${replacement.time} (el tiempo que te queda)`);
		}
	}

	dialogs['incident-result'].querySelector('[data-form]').addEventListener('submit', (event) => {
		event.preventDefault();
		const dialog = dialogs['incident-result'];
		if (!dialog.replacement) return;
		submitDialog(dialog, dialog.querySelector('[data-submit]'), async () => {
			const body = new FormData(event.target);
			body.append('decision', 'accept');
			const data = await post(dialog.info.urls.replacement, body);
			dialog.decided = true;
			reloadWithToast('Te movimos de espacio', data.message);
		});
	});

	// Closing the result without accepting ("No, gracias", Esc or the backdrop) declines the offer.
	// The server closes the reservation, so the page reloads to show it with the server's message.
	dialogs['incident-result'].addEventListener('close', async () => {
		const dialog = dialogs['incident-result'];
		if (!dialog.replacement || dialog.decided) return;
		dialog.decided = true;
		const body = new FormData(dialog.querySelector('[data-form]'));
		body.append('decision', 'decline');
		try {
			const data = await post(dialog.info.urls.replacement, body);
			reloadWithToast('Rechazaste el reemplazo', data.message);
		} catch (error) {
			showToast({ tone: 'error', title: 'No pudimos registrar tu respuesta', message: error.message });
		}
	});
})();
