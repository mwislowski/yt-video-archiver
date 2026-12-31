(function () {
  // each channel's avatar with data-full: its image in the <template> after the channel
  document.querySelectorAll('.channel .avatar[data-full]').forEach(function (avatar) {
    var full = avatar.closest('.channel').nextElementSibling;
    avatar.title = 'Open the full-size avatar';
    avatar.style.cursor = 'pointer';
    avatar.addEventListener('click', function () {
      var src = full.content.querySelector('img').getAttribute('src');
      var bytes = atob(src.slice(src.indexOf(',') + 1)), data = new Uint8Array(bytes.length);
      for (var i = 0; i < bytes.length; i++) data[i] = bytes.charCodeAt(i);
      var type = src.slice(5, src.indexOf(';'));
      window.open(URL.createObjectURL(new Blob([data], {type: type})), '_blank');
    });
  });
})();
