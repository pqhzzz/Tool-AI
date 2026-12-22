"use strict";

let resetCamera;
function stopCamera() {
  cameraSession += 1;
  cancelAnimationFrame(cameraFrame);
  cameraStream?.getTracks().forEach((track) => track.stop());
  cameraStream = undefined;
  resetCamera?.();
  resetCamera = undefined;
}

function qrReader() {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  return (source, width, height) => {
    if (!width || !height) return undefined;
    const scale = Math.min(1, 800 / Math.max(width, height));
    const frameWidth = Math.max(1, Math.round(width * scale));
    const frameHeight = Math.max(1, Math.round(height * scale));
    if (canvas.width !== frameWidth) canvas.width = frameWidth;
    if (canvas.height !== frameHeight) canvas.height = frameHeight;
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    return window.jsQR(data, canvas.width, canvas.height, { inversionAttempts: "dontInvert" })?.data;
  };
}

async function readQrPhoto(event, { onCode, status = "#inventory-status", photo = $("#qr-photo-start") } = {}) {
  const input = event.target;
  const file = input.files[0];
  input.value = "";
  if (!file) return;
  const room = $("#inventory-room").value;
  const session = cameraSession;
  photo.disabled = true;
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    if (session !== cameraSession || currentPage !== "tai-san") return;
    if (!onCode && ($("#inventory").hidden || $("#inventory-room").value !== room)) return;
    const code = qrReader()(image, image.naturalWidth, image.naturalHeight);
    if (!code) {
      showMessage(status, "Không tìm thấy QR trong ảnh. Chọn ảnh rõ, có trọn mã QR.", true);
    } else if (onCode) {
      onCode(code);
    } else if (scanned.has(code.trim().toUpperCase())) {
      showMessage(status, "Mã này đã có trong lượt kiểm kê.");
    } else {
      addCode(code);
    }
  } catch {
    if (session === cameraSession) showMessage(status, "Không đọc được ảnh. Hãy chọn lại ảnh hoặc nhập mã.", true);
  } finally {
    URL.revokeObjectURL(url);
    photo.disabled = false;
  }
}

async function startCamera({ onCode = addCode, status = "#inventory-status", video = camera, trigger = $("#camera-start") } = {}) {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    showMessage(status, "Trang này chưa truy cập được camera. Hãy mở LabDesk qua HTTPS trên điện thoại hoặc chọn ảnh QR.", true);
    return;
  }
  if (typeof window.jsQR !== "function") {
    showMessage(status, "Thiếu bộ đọc QR. Hãy tải lại trang hoặc nhập mã tài sản.", true);
    return;
  }
  stopCamera();
  const session = cameraSession;
  trigger.disabled = true;
  resetCamera = () => {
    video.srcObject = null;
    video.parentElement.hidden = true;
    trigger.disabled = false;
  };
  showMessage(status, "Đang mở camera…");
  try {
    const readQr = qrReader();
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
    if (session !== cameraSession) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    cameraStream = stream;
    video.srcObject = stream;
    video.parentElement.hidden = false;
    await video.play();
    if (session !== cameraSession) return;
    showMessage(status, "Đưa mã QR vào khung camera.");
    let lastRead = 0;
    function readFrame(now) {
      if (session !== cameraSession) return;
      try {
        if (now - lastRead > 260 && video.readyState >= 2) {
          lastRead = now;
          const code = readQr(video, video.videoWidth, video.videoHeight);
          if (code) onCode(code);
        }
        if (session === cameraSession) cameraFrame = requestAnimationFrame(readFrame);
      } catch {
        if (session !== cameraSession) return;
        stopCamera();
        showMessage(status, "Không đọc được hình từ camera. Bạn có thể chọn ảnh QR hoặc nhập mã.", true);
      }
    }
    cameraFrame = requestAnimationFrame(readFrame);
  } catch (error) {
    if (session !== cameraSession) return;
    stopCamera();
    const messages = {
      NotAllowedError: "Chưa có quyền camera. Hãy cho phép trong trình duyệt hoặc chọn ảnh QR.",
      NotFoundError: "Không tìm thấy camera trên thiết bị. Bạn có thể chọn ảnh QR.",
      NotReadableError: "Camera đang bận hoặc không mở được. Hãy đóng ứng dụng đang dùng camera hoặc chọn ảnh QR.",
    };
    showMessage(status, messages[error.name] || "Không mở được camera. Bạn có thể chọn ảnh QR hoặc nhập mã.", true);
  }
}
