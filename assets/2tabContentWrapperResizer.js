
function resizeContentWrapper() {
	heightTabs = document.getElementById("tab-menu-header").offsetHeight;
	heightMenu = document.getElementById("button-save-dashboard-wrapper").offsetHeight;
	heightTotal = document.getElementById("page-content").offsetHeight;
	document.getElementById("tab-content-wrapper").style.maxHeight = String(heightTotal - heightMenu - heightTabs) + 'px';
}

window.onresize = resizeContentWrapper;
