// Shows messages the server flashed as 'toast' (e.g. the welcome after logging in)
// with the same toast as Lot Management (include/toasts.html, lots.js).
(() => {
	const data = document.querySelector('[data-flash-toasts]');
	const layer = document.querySelector('[data-toasts]');
	const template = document.querySelector('#toast-template');
	if (!data || !layer || !template) return;

	const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

	function dismiss(toast) {
		if (!toast.isConnected || toast.dataset.closing !== undefined) return;
		const remove = () => {
			toast.remove();
			if (!layer.childElementCount && layer.hidePopover) layer.hidePopover();
		};
		if (reduceMotion.matches) {
			remove();
			return;
		}
		toast.dataset.closing = '';
		toast.addEventListener('animationend', remove, { once: true });
		setTimeout(remove, 400);
	}

	for (const { title, message = '', tone = 'success' } of JSON.parse(data.textContent)) {
		const toast = template.content.firstElementChild.cloneNode(true);
		toast.dataset.tone = tone;
		toast.setAttribute('role', tone === 'error' ? 'alert' : 'status');
		toast.querySelector('[data-toast-title]').textContent = title;
		toast.querySelector('[data-toast-message]').textContent = message;
		toast.querySelector('[data-toast-close]').addEventListener('click', () => dismiss(toast));
		layer.replaceChildren(toast);
		setTimeout(() => dismiss(toast), tone === 'error' ? 8000 : 5000);
	}
	if (layer.childElementCount && layer.showPopover && !layer.matches(':popover-open')) layer.showPopover();
})();
