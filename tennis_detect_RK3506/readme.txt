1. For detailed information about the SDK's components, features, and development, please refer to the SDK documentation for the corresponding chip series in the Software Development section of the Docume
   Taking CI13060 as an example, the reference link is as follows: https://document.chipintelli.com/%E8%BD%AF%E4%BB%B6%E5%BC%80%E5%8F%91/SDK/CI130X%E8%8A%AF%E7%89%87SDK/CI-SDK-Offline/

2. If you need to modify and adjust the relevant algorithm parameters in the SDK, please refer to the SDK documentation for the corresponding chip series in the Software Development section of the Documentation Center.
   Taking AEC as an example, the reference link is as follows:：https://document.chipintelli.com/%E8%BD%AF%E4%BB%B6%E5%BC%80%E5%8F%91/SDK/CI130X%E8%8A%AF%E7%89%87SDK/components/%E5%9B%9E%E5%A3%B0%E6%B6%88%E9%99%A4%E4%BD%BF%E7%94%A8%E8%AF%B4%E6%98%8E/

3. If the firmware size exceeds the flash capacity of the selected chip, please try again after switching to a smaller acoustic model, reducing the number of command words or voice prompts, or using a chip with larger flash capacity.

4. If algorithms are enabled, the system provides relatively less memory space for language model. To ensure normal recognition operation, please reduce the number of command words.


The firmware communication protocol is as follows:
<welcome>:AA 55 01 00 FB:AA 55 01 00 FB
<inactivate>:AA 55 02 6F FB:AA 55 02 00 FB
你好小亚:AA 55 03 00 FB:AA 55 03 00 FB
增大音量:AA 55 04 00 FB:AA 55 04 00 FB
减小音量:AA 55 05 00 FB:AA 55 05 00 FB
最大音量:AA 55 06 00 FB:AA 55 06 00 FB
中等音量:AA 55 07 00 FB:AA 55 07 00 FB
最小音量:AA 55 08 00 FB:AA 55 08 00 FB
开启播报:AA 55 09 00 FB:AA 55 09 00 FB
关闭播报:AA 55 0A 00 FB:AA 55 0A 00 FB
小车停车:AA 55 00 01 FB:AA 55 00 01 FB
停车:AA 55 00 02 FB:AA 55 00 02 FB
小车休眠:AA 55 00 03 FB:AA 55 00 03 FB
小车前进:AA 55 00 04 FB:AA 55 00 04 FB
小车后退:AA 55 00 05 FB:AA 55 00 05 FB
小车左转:AA 55 00 06 FB:AA 55 00 06 FB
小车右转:AA 55 00 07 FB:AA 55 00 07 FB
小车左旋:AA 55 00 08 FB:AA 55 00 08 FB
小车右旋:AA 55 00 09 FB:AA 55 00 09 FB
关灯:AA 55 00 0A FB:AA 55 00 0A FB
亮红灯:AA 55 00 0B FB:AA 55 00 0B FB
亮绿灯:AA 55 00 0C FB:AA 55 00 0C FB
亮蓝灯:AA 55 00 0D FB:AA 55 00 0D FB
亮黄灯:AA 55 00 0E FB:AA 55 00 0E FB
打开流水灯:AA 55 00 0F FB:AA 55 00 0F FB
打开渐变灯:AA 55 00 10 FB:AA 55 00 10 FB
打开呼吸灯:AA 55 00 11 FB:AA 55 00 11 FB
显示电量:AA 55 00 12 FB:AA 55 00 12 FB
导航去一号位:AA 55 00 13 FB:AA 55 00 13 FB
导航去二号位:AA 55 00 14 FB:AA 55 00 14 FB
导航去三号位:AA 55 00 15 FB:AA 55 00 15 FB
导航去四号位:AA 55 00 20 FB:AA 55 00 20 FB
回到原点:AA 55 00 21 FB:AA 55 00 21 FB
关闭巡线:AA 55 00 16 FB:AA 55 00 16 FB
巡红线:AA 55 00 17 FB:AA 55 00 17 FB
巡绿线:AA 55 00 18 FB:AA 55 00 18 FB
巡蓝线:AA 55 00 19 FB:AA 55 00 19 FB
巡黄线:AA 55 00 1A FB:AA 55 00 1A FB
开启跟随:AA 55 00 1B FB:AA 55 00 1B FB
关闭跟随:AA 55 00 1C FB:AA 55 00 1C FB
报警:AA 55 00 26 FB:AA 55 00 26 FB
向上:AA 55 00 27 FB:AA 55 00 27 FB
向下:AA 55 00 28 FB:AA 55 00 28 FB
向左:AA 55 00 29 FB:AA 55 00 29 FB
向右:AA 55 00 2A FB:AA 55 00 2A FB
夹紧:AA 55 00 2B FB:AA 55 00 2B FB
松开:AA 55 00 2C FB:AA 55 00 2C FB
鼓掌:AA 55 00 2D FB:AA 55 00 2D FB
点头:AA 55 00 2E FB:AA 55 00 2E FB
祈祷:AA 55 00 2F FB:AA 55 00 2F FB
跪下:AA 55 00 30 FB:AA 55 00 30 FB
初始位置:AA 55 00 31 FB:AA 55 00 31 FB
惊吓:AA 55 00 32 FB:AA 55 00 32 FB
叠罗汉:AA 55 00 33 FB:AA 55 00 33 FB
跳舞:AA 55 00 34 FB:AA 55 00 34 FB
夹方块:AA 55 00 35 FB:AA 55 00 35 FB
搬运:AA 55 00 36 FB:AA 55 00 36 FB
输入完成:AA 55 00 37 FB:AA 55 00 37 FB
输入结束:AA 55 00 38 FB:AA 55 00 38 FB
运动动作:AA 55 00 39 FB:AA 55 00 39 FB
清除动作:AA 55 00 3A FB:AA 55 00 3A FB
这是什么颜色:AA 55 00 3C FB:AA 55 00 3C FB
开始颜色分拣:AA 55 00 3D FB:AA 55 00 3D FB
开始颜色抓取:AA 55 00 46 FB:AA 55 00 46 FB
开始追踪人脸:AA 55 00 47 FB:AA 55 00 47 FB
开始追踪黄色:AA 55 00 48 FB:AA 55 00 48 FB
开始追踪红色:AA 55 00 49 FB:AA 55 00 49 FB
开始追踪绿色:AA 55 00 4A FB:AA 55 00 4A FB
开始追踪蓝色:AA 55 00 4B FB:AA 55 00 4B FB
取消追踪:AA 55 00 4C FB:AA 55 00 4C FB
夹取黄色:AA 55 00 4D FB:AA 55 00 4D FB
夹取红色:AA 55 00 4E FB:AA 55 00 4E FB
夹取绿色:AA 55 00 4F FB:AA 55 00 4F FB
夹取蓝色:AA 55 00 50 FB:AA 55 00 50 FB
推倒:AA 55 00 52 FB:AA 55 00 52 FB
开始分拣:AA 55 00 5C FB:AA 55 00 5C FB
红色:AA 55 00 57 FB:AA 55 00 57 FB
绿色:AA 55 00 58 FB:AA 55 00 58 FB
蓝色:AA 55 00 59 FB:AA 55 00 59 FB
黄色:AA 55 00 5A FB:AA 55 00 5A FB
不要:AA 55 00 5B FB:AA 55 00 5B FB
这是什么垃圾:AA 55 00 5E FB:AA 55 00 5E FB
这是红色:AA 55 FF 3D FB:AA 55 FF 3D FB
这是蓝色:AA 55 FF 3E FB:AA 55 FF 3E FB
这是绿色:AA 55 FF 3F FB:AA 55 FF 3F FB
这是黄色:AA 55 FF 40 FB:AA 55 FF 40 FB
识别到黄色:AA 55 FF 42 FB:AA 55 FF 42 FB
识别到绿色:AA 55 FF 43 FB:AA 55 FF 43 FB
识别到蓝色:AA 55 FF 44 FB:AA 55 FF 44 FB
识别到红色:AA 55 FF 49 FB:AA 55 FF 49 FB
初始化完成:AA 55 FF 58 FB:AA 55 FF 58 FB
这是易拉罐属于可回收垃圾:AA 55 FF 5E FB:AA 55 FF 5E FB
这是旧书包属于可回收垃圾:AA 55 FF 5F FB:AA 55 FF 5F FB
这是报纸属于可回收垃圾:AA 55 FF 60 FB:AA 55 FF 60 FB
这是书本属于可回收垃圾:AA 55 FF 61 FB:AA 55 FF 61 FB
这是注射器属于有毒垃圾:AA 55 FF 62 FB:AA 55 FF 62 FB
这是废旧电池属于有毒垃圾:AA 55 FF 63 FB:AA 55 FF 63 FB
这是过期化妆品属于有毒垃圾:AA 55 FF 64 FB:AA 55 FF 64 FB
这是过期药品属于有毒垃圾:AA 55 FF 65 FB:AA 55 FF 65 FB
这是鱼骨属于湿垃圾:AA 55 FF 66 FB:AA 55 FF 66 FB
这是西瓜皮属于湿垃圾:AA 55 FF 67 FB:AA 55 FF 67 FB
这是苹果核属于湿垃圾:AA 55 FF 68 FB:AA 55 FF 68 FB
这是鸡蛋壳属于湿垃圾:AA 55 FF 69 FB:AA 55 FF 69 FB
这是一次性筷子属于干垃圾:AA 55 FF 6A FB:AA 55 FF 6A FB
这是烟蒂属于干垃圾:AA 55 FF 6B FB:AA 55 FF 6B FB
这是桃核属于干垃圾:AA 55 FF 6C FB:AA 55 FF 6C FB
这是卫生纸属于干垃圾:AA 55 FF 5D FB:AA 55 FF 5D FB
放置完成:AA 55 FF 41 FB:AA 55 FF 41 FB
我刚夹取了:AA 55 FF 22 FB:AA 55 FF 22 FB
我可以开始动作输入:AA 55 FF 1D FB:AA 55 FF 1D FB
网球挥拍动作有问题:AA 55 FF 8A FB:AA 55 FF 8A FB
肩关节过度外展:AA 55 FF 8C FB:AA 55 FF 8C FB
早点休息吧不要过度疲劳:AA 55 FF 8E FB:AA 55 FF 8E FB
