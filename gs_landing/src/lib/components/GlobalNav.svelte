<script lang="ts">
	import { tick } from 'svelte';
	import GsLogoAnimation from '$lib/components/GsLogoAnimation.svelte';
	import Button from '$lib/components/Button.svelte';

	let { scrollAnimated = true, darkHero = false } = $props();

	let mobileNavOpen = $state(false);
	let productsOpen = $state(false);
	let mobileProductsOpen = $state(false);
	let navProgress = $state(0);
	let mobileMenuTrigger = $state<HTMLButtonElement>();
	let mobileMenuPanel = $state<HTMLElement>();

	// When darkHero is true and nav bg is still transparent, use light text
	// But NOT when mobile nav sheet is open (it has a white bg)
	let lightText = $derived(darkHero && navProgress < 0.5 && !mobileNavOpen);

	const demoHref = '/#contact';

	async function openMobileNav() {
		mobileNavOpen = true;
		await tick();
		mobileMenuPanel?.querySelector<HTMLElement>('button, a[href]')?.focus();
	}

	async function closeMobileNav(restoreFocus = true) {
		mobileNavOpen = false;
		mobileProductsOpen = false;
		if (restoreFocus) {
			await tick();
			mobileMenuTrigger?.focus();
		}
	}

	function toggleMobileNav() {
		if (mobileNavOpen) closeMobileNav();
		else openMobileNav();
	}

	function toggleProducts() {
		productsOpen = !productsOpen;
	}

	function closeProducts() {
		productsOpen = false;
	}

	function handleProductsKeydown(e: KeyboardEvent) {
		if (e.key !== 'Escape') return;
		closeProducts();
		if (mobileNavOpen) {
			e.preventDefault();
			closeMobileNav();
		}
	}

	function handleMobilePanelKeydown(e: KeyboardEvent) {
		if (e.key !== 'Tab' || !mobileMenuPanel) return;

		const focusable = Array.from(
			mobileMenuPanel.querySelectorAll<HTMLElement>(
				'button:not([disabled]), a[href], [tabindex="0"]'
			)
		).filter((element) => element.offsetParent !== null);

		if (!focusable.length) return;
		const first = focusable[0];
		const last = focusable[focusable.length - 1];

		if (e.shiftKey && document.activeElement === first) {
			e.preventDefault();
			last.focus();
		} else if (!e.shiftKey && document.activeElement === last) {
			e.preventDefault();
			first.focus();
		}
	}

	function handleClickOutside(e: MouseEvent) {
		const target = e.target as HTMLElement;
		if (!target.closest('.products-dropdown-container')) {
			closeProducts();
		}
	}

	$effect(() => {
		let ticking = false;
		const handler = () => {
			if (!ticking) {
				window.requestAnimationFrame(() => {
					let p = window.scrollY / 100;
					if (p < 0) p = 0;
					if (p > 1) p = 1;
					navProgress = p;
					ticking = false;
				});
				ticking = true;
			}
		};

		window.addEventListener('scroll', handler, { passive: true });
		handler();

		return () => {
			window.removeEventListener('scroll', handler);
		};
	});

	$effect(() => {
		document.body.style.overflow = mobileNavOpen ? 'hidden' : '';
		const coveredSurfaces = document.querySelectorAll<HTMLElement>('#main-content, footer');
		coveredSurfaces.forEach((element) => (element.inert = mobileNavOpen));

		return () => {
			document.body.style.overflow = '';
			coveredSurfaces.forEach((element) => (element.inert = false));
		};
	});
</script>

<div role="presentation" onclick={handleClickOutside} onkeydown={handleProductsKeydown}>
	<!-- Skip Link -->
	<a
		href="#main-content"
		class="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[100] focus:rounded-lg focus:bg-[#1B5E3B] focus:px-4 focus:py-2 focus:text-white focus:shadow-[0_4px_12px_rgba(0,0,0,0.08)]"
	>
		Skip to main content
	</a>

	<!-- Desktop Nav -->
	<nav
		class="fixed top-0 z-[60] flex w-full items-center justify-between px-6 py-4 md:px-14"
		aria-label="Main navigation"
	>
		<div
			class="absolute inset-0 z-[-1] border-b border-black/5 bg-white"
			style="opacity: {scrollAnimated ? navProgress : 1}; will-change: opacity;"
			aria-hidden="true"
		></div>
		<a href="/" class="flex items-center gap-2" aria-label="GardenSuite Home">
			<GsLogoAnimation class="h-7 w-auto shrink-0" />
			<span
				class="text-[18px] leading-[22px] font-medium tracking-[-0.01em] transition-colors duration-300 {lightText
					? 'text-white'
					: 'text-[#0A0A0A]'}"
			>
				GardenSuite
			</span>
		</a>
		{@render desktopLinks()}
		{@render desktopCta()}
		{@render mobileHamburger()}
	</nav>

	<!-- Mobile Nav Sheet -->
	{#if mobileNavOpen}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_no_static_element_interactions -->
		<div class="fixed inset-0 z-[55] bg-black/40 md:hidden" onclick={() => closeMobileNav()}></div>
		<div
			id="mobile-navigation-panel"
			bind:this={mobileMenuPanel}
			class="fixed inset-x-0 top-0 z-[58] flex flex-col bg-white px-6 pt-20 pb-8 shadow-[0_10px_28px_rgba(0,0,0,0.10)] md:hidden"
			style="overscroll-behavior: contain;"
			role="dialog"
			tabindex="-1"
			aria-modal="true"
			aria-label="Site navigation"
			onkeydown={handleMobilePanelKeydown}
		>
			<nav class="flex flex-col gap-1" aria-label="Mobile navigation">
				<button
					class="flex w-full items-center justify-between rounded-xl px-4 py-3 text-left text-[16px] font-semibold text-[#18181B] transition-colors hover:bg-[#FAFAF7]"
					onclick={() => (mobileProductsOpen = !mobileProductsOpen)}
					aria-expanded={mobileProductsOpen}
				>
					Products
					<svg
						width="16"
						height="16"
						viewBox="0 0 16 16"
						fill="none"
						class="transition-transform duration-200 {mobileProductsOpen ? 'rotate-180' : ''}"
						aria-hidden="true"
						><path
							d="M4 6l4 4 4-4"
							stroke="currentColor"
							stroke-width="1.5"
							stroke-linecap="round"
							stroke-linejoin="round"
						/></svg
					>
				</button>
				{#if mobileProductsOpen}
					<div class="flex flex-col gap-0.5 pb-2 pl-4">
						<a
							href="/products/attendance"
							class="rounded-lg px-4 py-2.5 text-[14px] font-medium text-[#52525B] transition-colors hover:bg-[#FAFAF7] hover:text-[#1A5C2E]"
							onclick={toggleMobileNav}>Face Attendance &amp; Smart Weighing</a
						>
						<a
							href="/products/payroll"
							class="rounded-lg px-4 py-2.5 text-[14px] font-medium text-[#52525B] transition-colors hover:bg-[#FAFAF7] hover:text-[#1A5C2E]"
							onclick={toggleMobileNav}>Automated Payroll</a
						>
						<a
							href="/products/factory"
							class="rounded-lg px-4 py-2.5 text-[14px] font-medium text-[#52525B] transition-colors hover:bg-[#FAFAF7] hover:text-[#1A5C2E]"
							onclick={toggleMobileNav}>Factory Production</a
						>
						<a
							href="/products/stores"
							class="rounded-lg px-4 py-2.5 text-[14px] font-medium text-[#52525B] transition-colors hover:bg-[#FAFAF7] hover:text-[#1A5C2E]"
							onclick={toggleMobileNav}>Store Management</a
						>
						<a
							href="/products/mis"
							class="rounded-lg px-4 py-2.5 text-[14px] font-medium text-[#52525B] transition-colors hover:bg-[#FAFAF7] hover:text-[#1A5C2E]"
							onclick={toggleMobileNav}>Daily Report</a
						>
						<a
							href="/erp-for-tea-industry"
							class="rounded-lg px-4 py-2.5 text-[14px] font-medium text-[#52525B] transition-colors hover:bg-[#FAFAF7] hover:text-[#1A5C2E]"
							onclick={toggleMobileNav}>ERP for Tea Industry</a
						>
					</div>
				{/if}
				<a
					href="/guides"
					class="rounded-xl px-4 py-3 text-[16px] font-semibold text-[#18181B] transition-colors hover:bg-[#FAFAF7]"
					onclick={toggleMobileNav}>Guides</a
				>
				<a
					href="/#features"
					class="rounded-xl px-4 py-3 text-[16px] font-semibold text-[#18181B] transition-colors hover:bg-[#FAFAF7]"
					onclick={toggleMobileNav}>Features</a
				>
				<a
					href="/#about"
					class="rounded-xl px-4 py-3 text-[16px] font-semibold text-[#18181B] transition-colors hover:bg-[#FAFAF7]"
					onclick={toggleMobileNav}>About</a
				>
				<a
					href="/#contact"
					class="rounded-xl px-4 py-3 text-[16px] font-semibold text-[#18181B] transition-colors hover:bg-[#FAFAF7]"
					onclick={toggleMobileNav}>Contact</a
				>
			</nav>
			<Button
				href={demoHref}
				label="Book Free Demo"
				variant="primary"
				size="md"
				class="mt-6 w-full"
				onclick={toggleMobileNav}
			/>
		</div>
	{/if}
</div>

{#snippet desktopLinks()}
	<div class="hidden items-center gap-1 md:flex">
		<!-- Products Dropdown -->
		<div
			role="presentation"
			class="products-dropdown-container relative"
			onkeydown={handleProductsKeydown}
		>
			<button
				class="inline-flex h-10 items-center justify-center rounded-full px-4 text-[14px] font-semibold transition-colors duration-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#1B5E3B]/30 {lightText
					? 'text-white/90 hover:bg-white/10 hover:text-white'
					: 'text-[#18181B] hover:bg-[#0000000A] hover:text-[#0A0A0A]'}"
				aria-label="Products menu"
				aria-expanded={productsOpen}
				aria-haspopup="true"
				onclick={toggleProducts}
			>
				Products
				<svg
					width="12"
					height="12"
					viewBox="0 0 12 12"
					fill="none"
					class="ml-1.5 opacity-60 transition-transform duration-200 {productsOpen
						? 'rotate-180'
						: ''}"
					aria-hidden="true"
					><path
						d="M3 4.5l3 3 3-3"
						stroke="currentColor"
						stroke-width="1.5"
						stroke-linecap="round"
						stroke-linejoin="round"
					/></svg
				>
			</button>
			<div
				class="absolute top-full left-1/2 z-50 mt-1 flex w-[620px] origin-top -translate-x-1/2 gap-3 rounded-xl border border-[#0000000F] bg-white p-3 shadow-[0_10px_30px_rgba(0,0,0,0.08)] transition-all duration-200 ease-out {productsOpen
					? 'pointer-events-auto visible translate-y-0 scale-100 opacity-100'
					: 'pointer-events-none invisible translate-y-1 scale-[0.97] opacity-0'}"
			>
				<div
					class="flex w-1/3 flex-col justify-between rounded-lg bg-gradient-to-b from-[#F0FDF4] to-[#DCFCE7] p-4"
				>
					<svg
						fill="none"
						viewBox="0 0 24 24"
						stroke-width="1.5"
						stroke="#1A5C2E"
						class="mb-2 h-8 w-8"
						aria-hidden="true"
						><path
							stroke-linecap="round"
							stroke-linejoin="round"
							d="M3.75 13.5l10.5-11.25L12 10.5h8.25L9.75 21.75 12 13.5H3.75z"
						/></svg
					>
					<div class="mt-4">
						<span class="block text-base leading-tight font-medium text-[#1A5C2E]"
							>GardenSuite<br />V3</span
						>
						<span class="mt-1.5 block text-xs leading-relaxed text-[#1A5C2E]/80"
							>One simple system for tea gardens.</span
						>
						<a
							href="/erp-for-tea-industry"
							class="mt-3 inline-block text-xs font-semibold text-[#1A5C2E] underline underline-offset-2 hover:text-[#14532D]"
							onclick={closeProducts}>ERP for Tea Industry →</a
						>
					</div>
				</div>
				<div class="grid w-2/3 grid-cols-2 gap-1">
					<a
						href="/products/attendance"
						class="group/item col-span-2 block rounded-lg p-3 transition-colors hover:bg-[#FAFAF7]"
						onclick={closeProducts}
						><div
							class="text-[13px] font-medium text-[#18181B] transition-colors group-hover/item:text-[#1A5C2E]"
						>
							Face Attendance &amp; Smart Weighing
						</div>
						<div class="mt-1 text-xs leading-relaxed text-[#71717A]">
							Helps reduce proxy attendance and links leaf weight to the worker.
						</div></a
					>
					<a
						href="/products/payroll"
						class="group/item block rounded-lg p-3 transition-colors hover:bg-[#FAFAF7]"
						onclick={closeProducts}
						><div
							class="text-[13px] font-medium text-[#18181B] transition-colors group-hover/item:text-[#1A5C2E]"
						>
							Automated Payroll
						</div>
						<div class="mt-1 text-xs leading-relaxed text-[#71717A]">
							Hazira, PF, bonus, and wages auto-ready.
						</div></a
					>
					<a
						href="/products/factory"
						class="group/item block rounded-lg p-3 transition-colors hover:bg-[#FAFAF7]"
						onclick={closeProducts}
						><div
							class="text-[13px] font-medium text-[#18181B] transition-colors group-hover/item:text-[#1A5C2E]"
						>
							Factory Production
						</div>
						<div class="mt-1 text-xs leading-relaxed text-[#71717A]">
							Track output and exact factory cost.
						</div></a
					>
					<a
						href="/products/stores"
						class="group/item block rounded-lg p-3 transition-colors hover:bg-[#FAFAF7]"
						onclick={closeProducts}
						><div
							class="text-[13px] font-medium text-[#18181B] transition-colors group-hover/item:text-[#1A5C2E]"
						>
							Store Management
						</div>
						<div class="mt-1 text-xs leading-relaxed text-[#71717A]">
							Know stock without chasing registers.
						</div></a
					>
					<a
						href="/products/mis"
						class="group/item block rounded-lg p-3 transition-colors hover:bg-[#FAFAF7]"
						onclick={closeProducts}
						><div
							class="text-[13px] font-medium text-[#18181B] transition-colors group-hover/item:text-[#1A5C2E]"
						>
							Daily Report
						</div>
						<div class="mt-1 text-xs leading-relaxed text-[#71717A]">
							See daily numbers on any device.
						</div></a
					>
				</div>
			</div>
		</div>
		<a
			href="/#features"
			class="inline-flex h-10 items-center justify-center rounded-full px-4 text-[14px] font-semibold transition-colors duration-300 {lightText
				? 'text-white/90 hover:bg-white/10 hover:text-white'
				: 'text-[#18181B] hover:bg-[#0000000A] hover:text-[#0A0A0A]'}">Features</a
		>
		<a
			href="/guides"
			class="inline-flex h-10 items-center justify-center rounded-full px-4 text-[14px] font-semibold transition-colors duration-300 {lightText
				? 'text-white/90 hover:bg-white/10 hover:text-white'
				: 'text-[#18181B] hover:bg-[#0000000A] hover:text-[#0A0A0A]'}">Guides</a
		>
		<a
			href="/#about"
			class="inline-flex h-10 items-center justify-center rounded-full px-4 text-[14px] font-semibold transition-colors duration-300 {lightText
				? 'text-white/90 hover:bg-white/10 hover:text-white'
				: 'text-[#18181B] hover:bg-[#0000000A] hover:text-[#0A0A0A]'}">About</a
		>
	</div>
{/snippet}

{#snippet desktopCta()}
	<div class="flex items-center gap-2">
		<a
			href="/#contact"
			class="mr-4 hidden h-10 items-center rounded-md px-2 text-[14px] font-semibold transition-colors duration-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#1B5E3B]/30 md:inline-flex {lightText
				? 'text-white/90 hover:text-white'
				: 'text-[#18181B] hover:text-[#0A0A0A]'}">Contact</a
		>
		<Button
			href={demoHref}
			label="Book Free Demo"
			variant="primary"
			size="sm"
			class="hidden md:flex"
		/>
	</div>
{/snippet}

{#snippet mobileHamburger()}
	<button
		bind:this={mobileMenuTrigger}
		class="flex h-11 w-11 items-center justify-center rounded-full transition-colors duration-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#1B5E3B]/30 md:hidden {lightText
			? 'text-white hover:bg-white/10'
			: 'text-[#0A0A0A] hover:bg-[#0000000A]'}"
		aria-label={mobileNavOpen ? 'Close menu' : 'Open menu'}
		aria-expanded={mobileNavOpen}
		aria-controls="mobile-navigation-panel"
		onclick={toggleMobileNav}
	>
		{#if mobileNavOpen}
			<svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true"
				><path
					d="M5 5l10 10M15 5L5 15"
					stroke="currentColor"
					stroke-width="1.5"
					stroke-linecap="round"
				/></svg
			>
		{:else}
			<svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true"
				><path
					d="M3 6h14M3 10h14M3 14h14"
					stroke="currentColor"
					stroke-width="1.5"
					stroke-linecap="round"
				/></svg
			>
		{/if}
	</button>
{/snippet}
