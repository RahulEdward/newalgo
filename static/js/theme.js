document.addEventListener('DOMContentLoaded', () => {
    const themeController = document.querySelector('.theme-controller');
    if (themeController) {
        // Set initial theme based on localStorage or system preference
        const currentTheme = localStorage.getItem('theme') || 'light';
        document.documentElement.setAttribute('data-theme', currentTheme);
        themeController.checked = currentTheme === 'black';

        // Listen for theme changes
        themeController.addEventListener('change', (e) => {
            const newTheme = e.target.checked ? 'black' : 'light';
            document.documentElement.setAttribute('data-theme', newTheme);
            localStorage.setItem('theme', newTheme);
        });
    }
});
