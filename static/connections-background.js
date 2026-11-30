(() => {
  const canvas = document.querySelector(".connections-background");
  const context = canvas.getContext("2d");
  if (!context) return;

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const nodes = [];
  const linkDistance = 155;
  let width = 0;
  let height = 0;
  let frame = null;
  let lastTime = null;

  function resize() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * pixelRatio);
    canvas.height = Math.round(height * pixelRatio);
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);

    const count = Math.max(22, Math.min(85, Math.round(width * height / 15000)));
    nodes.length = 0;
    for (let index = 0; index < count; index++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 6 + Math.random() * 13;
      nodes.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        radius: 1 + Math.random() * 1.5,
      });
    }
    draw();
  }

  function draw() {
    context.clearRect(0, 0, width, height);
    context.lineWidth = 1;
    for (const [index, node] of nodes.entries()) {
      for (let next = index + 1; next < nodes.length; next++) {
        const neighbor = nodes[next];
        const distance = Math.hypot(neighbor.x - node.x, neighbor.y - node.y);
        if (distance >= linkDistance) continue;
        context.strokeStyle = `rgba(255, 174, 136, ${.44 * (1 - distance / linkDistance)})`;
        context.beginPath();
        context.moveTo(node.x, node.y);
        context.lineTo(neighbor.x, neighbor.y);
        context.stroke();
      }
      context.fillStyle = node.radius > 2 ? "#ffb38db8" : "#d4a7cab0";
      context.beginPath();
      context.arc(node.x, node.y, node.radius, 0, Math.PI * 2);
      context.fill();
    }
  }

  function animate(now) {
    const elapsed = lastTime === null ? 0 : Math.min((now - lastTime) / 1000, .05);
    lastTime = now;
    for (const node of nodes) {
      node.x += node.vx * elapsed;
      node.y += node.vy * elapsed;
      // Bounce at the edges so nearby links move continuously across the frame.
      if (node.x < 0 || node.x > width) {
        node.x = Math.max(0, Math.min(width, node.x));
        node.vx *= -1;
      }
      if (node.y < 0 || node.y > height) {
        node.y = Math.max(0, Math.min(height, node.y));
        node.vy *= -1;
      }
    }
    draw();
    frame = requestAnimationFrame(animate);
  }

  function syncMotion() {
    if (document.hidden || reducedMotion.matches) {
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
      lastTime = null;
    } else if (frame === null) {
      frame = requestAnimationFrame(animate);
    }
  }

  window.addEventListener("resize", resize);
  document.addEventListener("visibilitychange", syncMotion);
  reducedMotion.addEventListener("change", syncMotion);
  resize();
  syncMotion();
})();
