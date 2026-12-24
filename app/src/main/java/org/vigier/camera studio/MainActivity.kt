package org.vigier.camerastudio

import android.Manifest
import android.content.ContentValues
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.os.*
import android.provider.MediaStore
import android.view.*
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.video.*
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat

@androidx.annotation.OptIn(androidx.camera.video.ExperimentalPersistentRecording::class)
class MainActivity : ComponentActivity() {
    private lateinit var previewView: PreviewView
    private lateinit var status: TextView
    private lateinit var zoom: SeekBar
    private lateinit var recBtn: Button
    private lateinit var pauseBtn: Button
    private lateinit var orientBtn: Button
    private lateinit var autoBtn: Button

    private var provider: ProcessCameraProvider? = null
    private var camera: Camera? = null
    private var recording: Recording? = null
    private var lens = CameraSelector.LENS_FACING_BACK
    private var paused = false
    private var auto = false
    private var landscape = false

    private val preview = Preview.Builder().build()
    // O mesmo VideoCapture é reutilizado ao trocar de câmera
    private val videoCapture = VideoCapture.Builder(
        Recorder.Builder().setQualitySelector(
            QualitySelector.from(
                Quality.FHD, FallbackStrategy.lowerQualityOrHigherThan(Quality.FHD)
            )
        ).build()
    ).setTargetFrameRate(android.util.Range(30, 30)).build()

    private lateinit var zoomText: TextView

    private val handler = Handler(Looper.getMainLooper())
    private val autoSwitch = object : Runnable {
        override fun run() {
            if (recording != null && auto && !paused) switchCamera()
            handler.postDelayed(this, 5000)
        }
    }

    private val permissions = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { if (granted(Manifest.permission.CAMERA)) startCamera() else status.text = "Permita o uso da câmera" }

    private fun granted(p: String) =
        ContextCompat.checkSelfPermission(this, p) == PackageManager.PERMISSION_GRANTED

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        buildUi()
        permissions.launch(arrayOf(Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO))
    }

    private fun button(label: String, row: LinearLayout, action: () -> Unit) = Button(this).apply {
        text = label
        setOnClickListener { action() }
        row.addView(this, LinearLayout.LayoutParams(0, -2, 1f))
    }

    private fun buildUi() {
        val root = FrameLayout(this)
        previewView = PreviewView(this).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
        root.addView(previewView)

        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(0xAA101218.toInt())
            setPadding(24, 16, 24, 16)
        }
        status = TextView(this).apply { setTextColor(-1) }
        zoom = SeekBar(this).apply {
            max = 100
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(s: SeekBar, v: Int, user: Boolean) {
                    if (user) camera?.cameraControl?.setLinearZoom(v / 100f)
                }
                override fun onStartTrackingTouch(s: SeekBar) {}
                override fun onStopTrackingTouch(s: SeekBar) {}
            })
        }
        panel.addView(status)
        zoomText = TextView(this).apply {
            setTextColor(-1)
            textSize = 18f
            gravity = Gravity.CENTER
            text = "Zoom 1.0x"
        }
        panel.addView(zoomText)
        val zoomRow = LinearLayout(this)
        fun step(label: String, delta: Int) = Button(this).apply {
            text = label
            setOnClickListener {
                zoom.progress = (zoom.progress + delta).coerceIn(0, 100)
                camera?.cameraControl?.setLinearZoom(zoom.progress / 100f)
            }
        }
        zoomRow.addView(step("−", -10))
        zoomRow.addView(zoom, LinearLayout.LayoutParams(0, -2, 1f))
        zoomRow.addView(step("+", 10))
        panel.addView(zoomRow)

        // Zoom com dois dedos na imagem
        val pinch = ScaleGestureDetector(this,
            object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
                override fun onScale(d: ScaleGestureDetector): Boolean {
                    val cam = camera ?: return true
                    val z = cam.cameraInfo.zoomState.value ?: return true
                    cam.cameraControl.setZoomRatio(
                        (z.zoomRatio * d.scaleFactor).coerceIn(z.minZoomRatio, z.maxZoomRatio)
                    )
                    return true
                }
            })
        previewView.setOnTouchListener { _, e -> pinch.onTouchEvent(e); true }

        val row1 = LinearLayout(this)
        pauseBtn = button("Pausar", row1) { togglePause() }
        pauseBtn.isEnabled = false
        recBtn = button("Gravar", row1) { toggleRecord() }
        button("Inverter", row1) { switchCamera() }
        val row2 = LinearLayout(this)
        orientBtn = button("Vertical", row2) { toggleOrientation() }
        autoBtn = button("Auto 5s: OFF", row2) {
            auto = !auto
            autoBtn.text = if (auto) "Auto 5s: ON" else "Auto 5s: OFF"
        }
        panel.addView(row1)
        panel.addView(row2)
        root.addView(panel, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        setContentView(root)
    }

    private fun startCamera() {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            provider = future.get()
            bind()
        }, ContextCompat.getMainExecutor(this))
    }

    private fun bind() {
        val p = provider ?: return
        val selector = CameraSelector.Builder().requireLensFacing(lens).build()
        try {
            camera?.cameraInfo?.zoomState?.removeObservers(this)
            p.unbindAll()
            preview.setSurfaceProvider(previewView.surfaceProvider)
            val cam = p.bindToLifecycle(this, selector, preview, videoCapture)
            camera = cam
            zoom.progress = 0
            cam.cameraControl.setLinearZoom(0f)
            cam.cameraInfo.zoomState.observe(this) {
                zoomText.text = "Zoom %.1fx".format(it.zoomRatio)
                zoom.progress = (it.linearZoom * 100).toInt()
            }
            val name = if (lens == CameraSelector.LENS_FACING_BACK) "Traseira" else "Frontal"
            status.text = "$name • Full HD 30 fps"
        } catch (e: Exception) {
            status.text = "Erro na câmera: ${e.message}"
        }
    }

    private fun switchCamera() {
        val next = if (lens == CameraSelector.LENS_FACING_BACK)
            CameraSelector.LENS_FACING_FRONT else CameraSelector.LENS_FACING_BACK
        val selector = CameraSelector.Builder().requireLensFacing(next).build()
        if (provider?.hasCamera(selector) != true) return
        lens = next
        bind()
    }

    private fun toggleRecord() {
        recording?.let { it.stop(); return }
        if (camera == null) return
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "studio_${System.currentTimeMillis()}")
            put(MediaStore.MediaColumns.MIME_TYPE, "video/mp4")
            put(MediaStore.MediaColumns.RELATIVE_PATH, "Movies/CameraStudio")
        }
        val output = MediaStoreOutputOptions.Builder(
            contentResolver, MediaStore.Video.Media.EXTERNAL_CONTENT_URI
        ).setContentValues(values).build()
        var pending = videoCapture.output.prepareRecording(this, output).asPersistentRecording()
        if (granted(Manifest.permission.RECORD_AUDIO)) pending = pending.withAudioEnabled()

        recording = pending.start(ContextCompat.getMainExecutor(this)) { event ->
            if (event is VideoRecordEvent.Status) {
                val s = event.recordingStats.recordedDurationNanos / 1_000_000_000
                status.text = "%s %02d:%02d".format(if (paused) "PAUSADO" else "REC", s / 60, s % 60)
            }
            if (event is VideoRecordEvent.Finalize) {
                recording = null
                paused = false
                handler.removeCallbacks(autoSwitch)
                recBtn.text = "Gravar"
                pauseBtn.text = "Pausar"
                pauseBtn.isEnabled = false
                orientBtn.isEnabled = true
                status.text = if (event.hasError()) "Erro na gravação: ${event.error}"
                else "Salvo em Movies/CameraStudio"
            }
        }
        recBtn.text = "Parar"
        pauseBtn.isEnabled = true
        orientBtn.isEnabled = false
        handler.postDelayed(autoSwitch, 5000)
    }

    private fun togglePause() {
        val r = recording ?: return
        paused = !paused
        if (paused) r.pause() else r.resume()
        pauseBtn.text = if (paused) "Retomar" else "Pausar"
    }

    private fun toggleOrientation() {
        landscape = !landscape
        requestedOrientation = if (landscape) ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
        else ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        val rotation = if (landscape) Surface.ROTATION_90 else Surface.ROTATION_0
        preview.targetRotation = rotation
        videoCapture.targetRotation = rotation
        orientBtn.text = if (landscape) "Horizontal" else "Vertical"
    }

    override fun onStop() {
        recording?.stop()
        super.onStop()
    }
}
