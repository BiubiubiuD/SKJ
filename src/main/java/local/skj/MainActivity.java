package local.skj;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.widget.*;
import java.time.LocalDateTime;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.IntConsumer;

public final class MainActivity extends Activity {
    private static final String[] PERMISSIONS = {Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT};
    private static final int INK = 0xff173b36, MUTED = 0xff536962, GREEN = 0xff155850;
    private static final int WHITE = 0xffffffff, MINT = 0xffc9f5dc;
    private BleSession session;
    private final List<Button> commands = new ArrayList<>();
    private final ArrayDeque<String> history = new ArrayDeque<>();
    private LinearLayout page, sections;
    private ScrollView scroll;
    private Button connect, refresh, stop, debug;
    private TextView state, values, info, details, logText;
    private int section;
    private AlertDialog prompt;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (saved != null) {
            section = saved.getInt("section");
        }
        showRemote();
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    private GradientDrawable shape(int color, int radius) {
        GradientDrawable background = new GradientDrawable();
        background.setCornerRadius(dp(radius));
        background.setColor(color);
        return background;
    }

    private LinearLayout group(LinearLayout parent, int orientation, int top, int color) {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(orientation);
        view.setGravity(Gravity.CENTER_VERTICAL);
        if (color != 0) view.setBackground(shape(color, 22));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(top);
        parent.addView(view, params);
        return view;
    }

    private TextView label(LinearLayout parent, String title, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(title);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(Typeface.DEFAULT_BOLD);
        view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view, parent.getOrientation() == LinearLayout.HORIZONTAL
                ? new LinearLayout.LayoutParams(0, -2, 1) : new LinearLayout.LayoutParams(-1, -2));
        return view;
    }

    private Button button(LinearLayout parent, String title, int width, int height,
                          int background, int foreground, Runnable click) {
        Button button = new Button(this);
        button.setText(title);
        button.setTextColor(foreground);
        button.setTextSize(16);
        button.setAllCaps(false);
        button.setTypeface(Typeface.DEFAULT_BOLD);
        button.setStateListAnimator(null);
        button.setPadding(dp(4), 0, dp(4), 0);
        button.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(0x29115950), shape(background, 15), null));
        button.setOnClickListener(view -> click.run());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(width), dp(height), width == 0 ? 1 : 0);
        if (parent.getChildCount() > 0) params.setMarginStart(dp(6));
        parent.addView(button, params);
        return button;
    }

    private void showRemote() {
        commands.clear();
        session = new BleSession(this, this::render, history);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            var bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
        setContentView(root);
        LinearLayout upper = group(root, 1, 0, 0);
        upper.setPadding(dp(16), dp(6), dp(16), 0);

        LinearLayout header = group(upper, 0, 0, 0);
        label(header, "SKJ 智能马桶", 23, INK, true);
        debug = button(header, "蓝牙日志", 94, 48, 0, GREEN, () -> showSection(section == 3 ? 0 : 3));
        LinearLayout panel = group(upper, 1, 10, GREEN);
        panel.setPadding(dp(14), dp(8), dp(14), dp(8));
        LinearLayout top = group(panel, 0, 0, 0);
        state = label(top, "", 14, WHITE, true);
        connect = button(top, "", 88, 48, MINT, INK, this::connect);
        info = label(panel, "", 13, 0xffd5e8e4, false);

        LinearLayout status = group(upper, 0, 2, 0);
        values = label(status, "", 14, MUTED, false);
        refresh = button(status, "刷新", 62, 48, 0, GREEN, () -> session.query());
        sections = group(upper, 0, 0, 0);
        scroll = new ScrollView(this);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(6), dp(16), dp(12));
        scroll.addView(page);
        LinearLayout bottom = group(root, 0, 0, 0);
        bottom.setPadding(dp(16), dp(6), dp(16), dp(8));
        stop = button(bottom, "■   停止清洗", 0, 56, 0xfffce0dc, 0xffa02922, () -> {
            session.stop();
        });
        showSection(section);
    }

    private void showSection(int index) {
        section = index;
        commands.clear();
        logText = details = null;
        sections.removeAllViews();
        page.removeAllViews();
        String[] titles = new String[]{"日常", "温度", "状态"};
        for (int i = 0; i < titles.length; i++) {
            int target = i;
            boolean selected = index == i;
            button(sections, titles[i], 0, 48, selected ? GREEN : WHITE, selected ? WHITE : GREEN,
                    () -> showSection(target)).setSelected(selected);
        }
        debug.setText(index == 3 ? "返回遥控" : "蓝牙日志");
        if (index == 3) {
            LinearLayout row = group(page, 0, 6, 0);
            button(row, "复制日志", 0, 48, MINT, INK, () ->
                    getSystemService(ClipboardManager.class).setPrimaryClip(
                            ClipData.newPlainText("SKJ 智能马桶", String.join("\n", history))));
            button(row, "清空", 84, 48, WHITE, MUTED, () -> {
                history.clear();
                render();
            });
            note("本次打开期间最近 120 条，最新在上。TX 为发送请求，RX 为设备回包，GATT 0 表示蓝牙写入成功。");
            logText = label(page, "", 13, INK, false);
            logText.setTypeface(Typeface.MONOSPACE);
            logText.setTextIsSelectable(true);
        } else {
            if (index == 0) daily();
            else if (index == 1) temperatures();
            else {
                reports();
                note("状态字段按现有协议推算，部分数值和单位需要对照原遥控器确认。");
                note("待核对 · 未开放写入\n翻圈与冲水量共用指令码。水压、喷杆位置、节能、语音、雷达、脚感、自动开关盖、杀菌及耗材复位仍需核对参数。");
            }
        }
        scroll.scrollTo(0, 0);
        render();
    }

    private void note(String text) {
        label(page, text, 14, MUTED, false);
    }

    private void reports() {
        label(page, "设备回报", 17, INK, true);
        LinearLayout panel = group(page, 1, 4, WHITE);
        panel.setPadding(dp(12), dp(8), dp(12), dp(8));
        details = label(panel, "", 15, GREEN, false);
        details.setLineSpacing(dp(4), 1);
    }

    private LinearLayout row(String title) {
        LinearLayout row = group(page, 0, 8, WHITE);
        row.setPadding(dp(8), dp(6), dp(6), dp(6));
        if (!title.isEmpty()) label(row, title, 15, INK, true);
        return row;
    }

    private Button command(LinearLayout row, String title, Runnable action) {
        Button control = button(row, title, 0, 50, 0xffe4f3ed, GREEN, action);
        commands.add(control);
        return control;
    }

    private void choices(String title, String[] names, IntConsumer action) {
        LinearLayout row = row(title);
        for (int i = 0; i < names.length; i++) {
            int value = i;
            command(row, names[i], () -> action.accept(value));
        }
    }

    private void confirm(String title, String message, Runnable action) {
        BleSession current = session;
        prompt = new AlertDialog.Builder(this).setTitle(title).setMessage(message)
                .setNegativeButton("取消", null)
                .setPositiveButton("执行", (dialog, which) -> {
                    if (current == session && session.idle()) action.run();
                }).show();
    }

    private void daily() {
        choices("夜灯", new String[]{"开", "关"}, n -> session.control(Protocol.toilet(0x1a, 1 - n)));
        LinearLayout flush = row("冲水");
        toiletAction(flush, "小冲", 0x17);
        toiletAction(flush, "大冲", 7);
        LinearLayout wash = row("");
        toiletAction(wash, "臀洗", 2);
        toiletAction(wash, "妇洗", 1);
        toiletAction(wash, "烘干", 4);
        LinearLayout bowl = row("");
        toiletAction(bowl, "翻盖", 5);
        toiletAction(bowl, "气泡", 0x12);
        toiletAction(bowl, "润壁", 0xe3);
        toiletAction(row(""), "喷杆自洁", 0x11);
        note("仅已知协议请求，实际功能尚需现场验证。首次先试夜灯；清洗/烘干还需近期入座状态。翻圈、水压和自动功能未开放。");
    }

    private void toiletAction(LinearLayout row, String title, int code) {
        command(row, title, () -> confirm(title, "请现场确认设备可操作。停止清洗不能撤销冲水。",
                () -> { if (code == 1 || code == 2 || code == 4) { if (!session.occupied()) { info.setText("未确认近期入座状态，已拒绝执行"); return; } } session.control(Protocol.toilet(code, 0)); }));
    }

    private void temperatures() {
        note("显示的是档位参考温度。首次测试建议从最低档开始。");
        String[] heat = {"关", "34°", "37°", "40°"};
        temperature("水温", 0x10, heat);
        temperature("座温", 0x30, heat);
        temperature("风温", 0x20, new String[]{"关", "40°", "45°", "50°"});
        reports();
    }

    private void temperature(String title, int code, String[] levels) {
        choices(title, levels, n -> confirm(title + " · " + levels[n], "将修改设备档位，请核对实际温度。",
                () -> session.control(Protocol.toilet(code, n))));
    }

    private boolean permitted() {
        for (String permission : PERMISSIONS)
            if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) return false;
        return true;
    }

    @SuppressLint("MissingPermission")
    private void connect() {
        if (session.active) {
            session.disconnect();
            return;
        }
        if (!permitted()) {
            requestPermissions(PERMISSIONS, 1);
            return;
        }
        BluetoothAdapter adapter = getSystemService(BluetoothManager.class).getAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            info.setText("请先在系统设置中开启蓝牙");
            return;
        }
        session = new BleSession(this, this::render, history);
        session.scan(adapter, (names, devices) -> {
            if (isFinishing()) return;
            prompt = new AlertDialog.Builder(this).setTitle("选择自己的 SKJ 马桶")
                    .setItems(names, (dialog, i) -> session.connectDevice(devices.get(i)))
                    .setNegativeButton("取消", (dialog, i) -> session.disconnect())
                    .setOnCancelListener(dialog -> session.disconnect()).show();
        });
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request != 1) return;
        if (permitted()) connect();
        else info.setText("连接需要「附近的设备」权限，请在应用设置中允许");
    }

    private void render() {
        state.setText("SKJ 智能马桶\n" + (session.ready ? "●  已连接" : session.active ? "●  连接中" : "○  未连接"));
        connect.setText(session.ready ? "断开" : session.active ? "取消连接" : "搜索连接");
        values.setText(session.ready ? session.readings() : "暂无设备状态");
        info.setText(session.message);
        if (details != null) details.setText(session.ready ? session.details() : "连接后显示设备回报");
        if (logText != null) logText.setText(history.isEmpty() ? "暂无记录" : String.join("\n", history));
        boolean canLeave = !session.ready || session.idle();
        debug.setEnabled(canLeave);
        for (int index = 0; index < sections.getChildCount(); index++) sections.getChildAt(index).setEnabled(canLeave);
        connect.setEnabled(canLeave);
        for (Button command : commands) {
            command.setEnabled(session.idle());
            command.setAlpha(command.isEnabled() ? 1 : 0.53f);
        }
        refresh.setEnabled(session.idle());
        refresh.setAlpha(session.idle() ? 1 : 0.45f);
        stop.setEnabled(session.ready);
        stop.setAlpha(session.ready ? 1 : 0.55f);
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        out.putInt("section", section);
        super.onSaveInstanceState(out);
    }

    @Override protected void onPause() {
        if (prompt != null) prompt.dismiss();
        super.onPause();
    }

    @Override protected void onStop() {
        session.disconnect();
        super.onStop();
    }
}
