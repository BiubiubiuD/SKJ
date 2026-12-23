package local.skj;

import android.annotation.SuppressLint;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelUuid;
import java.util.*;
import java.time.LocalTime;
import java.util.function.BiConsumer;

@SuppressLint("MissingPermission")
final class BleSession extends BluetoothGattCallback {
    private final Context context;
    private final Runnable changed;
    private final ArrayDeque<String> history;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Protocol device = Protocol.TOILET;
    private Protocol.Readings readings = new Protocol.Readings();
    private BluetoothLeScanner scanner;
    private BluetoothGatt link;
    private BluetoothGattCharacteristic output;
    private final Map<String, BluetoothDevice> candidates = new LinkedHashMap<>();
    private BiConsumer<String[], List<BluetoothDevice>> selection;
    private boolean pending, stopping, stopRequested;
    private int writeType;
    boolean active, ready;
    String message = "请靠近设备，退出原厂遥控应用并搜索";
    private final Runnable timeout = () -> close("蓝牙连接或写入超时；请使用实体遥控器");
    private final Runnable finishScan = () -> {
        stopScan();
        if (!active) return;
        List<BluetoothDevice> devices = new ArrayList<>(candidates.values());
        if (devices.isEmpty()) {
            close("未找到匹配设备，请靠近后重试");
            return;
        }
        String[] names = new String[devices.size()];
        for (int i=0; i < names.length; i++) {
            BluetoothDevice candidate = devices.get(i);
            names[i] = "SKJ / VCX-Knob · " + candidate.getAddress();
        }
        status("请选择属于你的设备");
        selection.accept(names, devices);
    };
    BleSession(Context context, Runnable changed, ArrayDeque<String> history) {
        this.context = context.getApplicationContext(); this.changed = changed; this.history = history;
    }
    private void status(String text) { message = text; log(text); changed.run(); }
    private void log(String text) {
        history.addFirst(LocalTime.now() + " " + text);
        if(history.size() > 120) history.removeLast();
    }
    String readings() { return readings.display(); }
    String details() { return readings.details(); }
    boolean idle() { return ready && !pending && !stopRequested; }
    boolean occupied() {
        return ready && Boolean.TRUE.equals(readings.seated) &&
                System.nanoTime() - readings.seatedAt < 3_000_000_000L;
    }
    void scan(BluetoothAdapter adapter, BiConsumer<String[], List<BluetoothDevice>> selected) {
        if (active) return;
        selection = selected;
        candidates.clear();
        readings = new Protocol.Readings();
        scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) { close("请开启蓝牙"); return; }
        active = true; status("搜索附近 SKJ / VCX-Knob（不会自动连接）");
        try {
            scanner.startScan(List.of(new ScanFilter.Builder().setDeviceName("VCX-Knob").build(),
                            new ScanFilter.Builder().setServiceUuid(new ParcelUuid(device.service)).build()),
                    new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), callback);
            handler.postDelayed(finishScan, 6000);
        } catch (RuntimeException e) { close("无法启动扫描，请检查蓝牙权限"); }
    }
    private final ScanCallback callback = new ScanCallback() {
        @Override public void onScanResult(int type, ScanResult result) {
            handler.post(() -> {
                if (scanner != null && active) candidates.put(result.getDevice().getAddress(), result.getDevice());
            });
        }
        @Override public void onScanFailed(int error) { handler.post(() -> close("扫描失败 ("+ error + ")")); }
    };
    private void stopScan() {
        if (scanner != null) {
            try { scanner.stopScan(callback); } catch (RuntimeException ignored) {}
            scanner = null;
        }
    }
    void connectDevice(BluetoothDevice selected) {
        if (!active || link != null || !candidates.containsValue(selected)) return;
        try {
            status("正在连接所选设备");
            deadline(12000);
            link = selected.connectGatt(context, false, this, BluetoothDevice.TRANSPORT_LE);
            if (link == null) close("无法建立连接");
        } catch (RuntimeException e) { close("连接失败"); }
    }
    private void deadline(int ms) { handler.removeCallbacks(timeout); handler.postDelayed(timeout, ms); }
    @Override public void onConnectionStateChange(BluetoothGatt gatt, int code, int state) {
        handler.post(() -> {
            if (gatt != link) return;
            if(code != BluetoothGatt.GATT_SUCCESS || state == BluetoothProfile.STATE_DISCONNECTED) close("连接已断开 ("+code+")");
            else if(state == BluetoothProfile.STATE_CONNECTED && !gatt.discoverServices()) close("无法发现服务");
        });
    }
    @Override public void onServicesDiscovered(BluetoothGatt gatt, int code) {
        handler.post(() -> {
            if(gatt != link) return;
            BluetoothGattService service = gatt.getService(device.service);
            if(code != 0 || service == null) { close("服务不匹配，停止连接"); return; }
            output = service.getCharacteristic(device.write);
            BluetoothGattCharacteristic input = service.getCharacteristic(device.notifyId);
            BluetoothGattDescriptor descriptor = input == null ? null : input.getDescriptor(UUID.fromString("00002902-0000-1000-8000-00805f9b34fb"));
            if(output == null || descriptor == null) { close("未找到读写通道"); return; }
            int prop = output.getProperties();
            boolean noResponse = (prop & BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE) != 0;
            if(!noResponse && (prop & BluetoothGattCharacteristic.PROPERTY_WRITE) == 0) { close("设备不支持写入"); return; }
            writeType = noResponse ? BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE : BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT;
            if(!gatt.setCharacteristicNotification(input, true) ||
                    gatt.writeDescriptor(descriptor, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE) != BluetoothStatusCodes.SUCCESS) close("无法订阅状态");
        });
    }
    @Override public void onDescriptorWrite(BluetoothGatt gatt, BluetoothGattDescriptor descriptor, int code) {
        handler.post(() -> {
            if(gatt != link) return;
            if(code != 0) { close("订阅失败"); return; }
            handler.removeCallbacks(timeout);
            ready = true; status("已连接，仅等待设备状态");
        });
    }
    @Override public void onCharacteristicChanged(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic, byte[] data) {
        handler.post(() -> {
            if(gatt != link || !ready || !device.notifyId.equals(characteristic.getUuid())) return;
            if(readings.accept(data)) { message = "收到状态 · " + LocalTime.now(); changed.run(); }
            else log("忽略未验证格式");
        });
    }
    void query() { if(idle()) send(device.query(),false); }
    void control(byte[] data) {
        if (!idle()) return;
        int cmd = data[3] & 255;
        if ((cmd==1 || cmd==2 || cmd==4) && !occupied()) { status("未确认近期入座状态，禁止操作"); return; }
        send(data,false);
    }
    void stop() {
        if(!ready || stopping) return;
        if(pending) { stopRequested=true; deadline(650); status("等待当前写入结束，优先发送停止"); }
        else send(device.stop(),true);
    }
    private void send(byte[] data, boolean stop) {
        if(!ready || pending) return;
        pending=true; stopping=stop; deadline(stop ? 900 : 3000);
        log(stop ? "TX 停止请求" : "TX 请求");
        if(link.writeCharacteristic(output,data,writeType)!=BluetoothStatusCodes.SUCCESS) close("写入失败，动作未确认");
    }
    @Override public void onCharacteristicWrite(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic, int code) {
        handler.post(() -> {
            if(gatt != link || !pending) return;
            handler.removeCallbacks(timeout);
            pending=false;
            boolean wasStop=stopping; stopping=false;
            if(stopRequested && !wasStop) { stopRequested=false; stop(); return; }
            stopRequested=false;
            if(code != 0) { close("写入失败 ("+code+")，动作未确认"); return; }
            status(wasStop ? "停止请求已发送，请确认实际状态" : "请求已发送，请确认实际状态");
        });
    }
    void disconnect() { close("已断开；正在运行的功能请用实体遥控器停止"); }
    private void close(String reason) {
        handler.removeCallbacksAndMessages(null);
        stopScan();
        if(link != null) { link.close(); link=null; }
        ready=active=pending=stopping=stopRequested=false;
        readings = new Protocol.Readings();
        status(reason);
    }
}
